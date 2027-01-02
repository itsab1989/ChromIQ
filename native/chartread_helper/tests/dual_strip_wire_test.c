/* dual_strip_wire_test: the i1Pro 2 dual scan BY HAND IN STRIPS (4.3.72,
 * helper 2026-11-29a), run as the real helper (chromiq_chartread.c compiled
 * with -DCQ_FAKE_USB_TEST and its main renamed cq_helper_main) through the
 * REAL vendored i1Pro 2 driver, on a FAKE USB layer. Nothing here touches
 * real hardware.
 *
 *   dual_strip_wire_test <scratch dir> -- <helper arguments...>
 *
 * The scratch directory is ArgyllCMS's calibration cache for the run
 * (XDG_CACHE_HOME). The instrument's BUTTON is a file: the test creates
 * "<scratch>/press" and the fake's switch thread takes it (one press) as the
 * driver's own switch thread does with the instrument's switch (it counts
 * m->switch_count; nothing on the wire, as for a real press whose 0x84
 * report this fake does not print).
 *
 * What the fake instrument does, as far as the recordings of X-Rite
 * i1Profiler's dual scans show it (tests/data/i1pro2_dual_wire_shape.json):
 *   - a trigger with the scan bit (0x0001) delivers a pass of readings on
 *     0x82 that ends with a short read (the button released);
 *   - "ruler start" (0x0004) opens the ruler stream on 0x85, "ruler end"
 *     (0x0008) closes it with a short read once its pass is over;
 *   - a lamp pass ArgyllCMS cannot cut into patches (flat readings: "Not
 *     enough patches"), every one by default.
 * CQ_WIRE_LAMP_PATCHES=<n> with CQ_WIRE_LAMP_OK=<k>: the first k lamp passes
 * have n patches ArgyllCMS can cut (paper, 40 readings a patch, paper).
 * CQ_WIRE_SHORT_AT=<k>: the dark read of the k-th press comes back short, as
 * an instrument's "Read less bytes for measurement read than expected".
 * 4.3.130 (the opt-in red at once): CQ_WIRE_UV_READINGS=<n>: the closing press
 * is a tap, its pass has n readings. CQ_WIRE_UV=timeout: the UV pass's read
 * times out and the ruler stream runs on.
 * 2026-12-31: CQ_WIRE_UV_TAPS=<k>: only the first k UV passes are such taps.
 * CQ_WIRE_UV_CLOCKS=<k>: the first k UV passes run with one integration clock more
 * than the calibration (calibration_mismatch). CQ_WIRE_UV=gone: the cable is
 * pulled when a strip's UV pass begins: from then on every transfer fails.
 * 4.3.131: every light program takes the time a real i1Pro 2 was recorded to
 * take, per 64-byte packet: 5.7 ms while the ruler stream runs (5.65 to 5.76 in
 * 21 recorded blues), 2.0 ms while it does not (1.95 to 1.99 in 24 writes), and
 * the driver's TIME LIMIT is real: a write that needs longer comes back at the
 * limit as timed out. "WIRE LIGHT-TIMEOUT <taken> of <size> limit <ms>" is what
 * the instrument took; the driver is told 0, as the real icoms_usb_rw (usbio.c)
 * does after every time-out. CQ_WIRE_OPEN_US / CQ_WIRE_CLOSED_US=<n>: another rate, in
 * microseconds a packet. CQ_WIRE_RED=ctl | bulk | stall: the request of a red
 * over the open stream times out, or half of its bytes are taken, or none.
 * 4.3.134: CQ_WIRE_RULER=moves (with CQ_WIRE_LAMP_PATCHES): the ruler's stream is
 * the movement of the two passes, one sample per integration clock as on the
 * instrument: MOVE_READINGS readings a step along the lamp pass, a pause, and back
 * again in the UV pass, whose readings see the same patches. =lost4 (any number): the
 * first four steps of the way back are missing from the stream; =jump: one change of two codes
 * at once in the middle of the way back; =tremble: the edge trembles in the pause.
 * CQ_WIRE_PRESS_LATE=1: the button is pressed in the wait for the first UV pass
 * when a light is already due and before the helper sends it (the driver looks
 * for lights before it looks at the button).
 * And ONE planted fault, modelled on a tester's i1Pro 2 (two lost connections
 * on 29 Nov 2026): a LIT trigger that does not carry "ruler end" sent while
 * the stream is open (a dark one before the UV pass is what i1Profiler sends
 * too) WEDGES the instrument: from then on every read comes back
 * short and every light request times out, until the process ends (a
 * replug). The trace says "WIRE WEDGED" when that happens.
 *
 * Every USB request goes to STDERR as one line ("WIRE CTL d4 <hex>", "WIRE RD
 * 82 <n>", "WIRE WR 03 <hex>"); the ruler stream is not printed, only its end
 * ("WIRE RULER END short") and, at the close, whether it is still open
 * ("WIRE STATE uv_en <n> lit <n> stream <open|closed>").
 * The readings are INVENTED (a flat dark, a flat lamp white, a wavelength-LED
 * peak, a faint UV-LED level); the EEPROM values are invented in the shape of
 * the driver's (no instrument data).
 * AGPL-3.0 like the rest of the helper (see ../../instlib/License.txt). */

#ifdef SALONEINSTLIB
#include "sa_config.h"
#else
#include "aconfig.h"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "numsup.h"
#include "rspl1.h"
#include "cgats.h"
#include "xspect.h"
#include "insttypes.h"
#include "conv.h"
#include "icoms.h"
#include "inst.h"
#include "i1pro.h"
#include "i1pro_imp.h"
#include "cq_dual.h"

int cq_helper_main(int argc, char *argv[]);

#define NRAW 128
#define NSEN 134
#define NWAV 36
#define DARK_LEVEL 1000
#define WL_PEAK_RAW 60.3
#define PASS_READINGS 300		/* readings of one hand pass (1.5 s) */

static const char *scratch = ".";
static i1proimp *the_m = NULL;
static volatile int last_flags = -1;
static volatile int scan_left = 0;		/* readings left in the pass under way */
static volatile int scan_total = 0;		/* readings of the pass under way */
static int lamp_patches = 0;			/* CQ_WIRE_LAMP_PATCHES: a lamp pass with this many patches */
static int lamp_bad_first = 0;		/* CQ_WIRE_LAMP_BAD_FIRST: how many lamp passes before those are flat */
static int lamp_ok_left = 0;			/* CQ_WIRE_LAMP_OK: how many lamp passes are cut into patches */
static int short_at = 0;				/* CQ_WIRE_SHORT_AT: this press's dark read comes back short */
static int uv_readings = 0;			/* CQ_WIRE_UV_READINGS */
static int alike_bins = 0;			/* CQ_WIRE_ALIKE=n: the n raw bins at both ends read the same on every patch */
static int uv_taps = 1 << 30;			/* CQ_WIRE_UV_TAPS */
static int uv_clocks_off = 0;			/* CQ_WIRE_UV_CLOCKS */
static int uv_timeout = 0;				/* CQ_WIRE_UV=timeout */
static int uv_gone = 0;					/* CQ_WIRE_UV=gone */
static volatile int gone = 0;			/* ...and it is out */
static const char *red_fault = "";		/* CQ_WIRE_RED */
static int open_us = 5700;				/* CQ_WIRE_OPEN_US: a 64-byte packet over the open stream */
static int press_late = 0;				/* CQ_WIRE_PRESS_LATE */
#define MOVE_READINGS 4				/* readings a ruler step */
#define MOVE_CLOCKS 139				/* the scan's integration clocks */
#define MOVE_PAUSE 20000				/* samples between the passes */
static int ruler_moves = 0, ruler_lost = 0, ruler_jump = 0, ruler_trembles = 0;	/* CQ_WIRE_RULER */
static volatile long mpos = 0;			/* samples of the moving stream handed out */
static int closed_us = 2000;			/* CQ_WIRE_CLOSED_US: ...with the stream closed */
static volatile int presses = 0;
static volatile int scanning = 0;
static volatile int stream_open = 0;	/* the ruler stream runs */
static volatile int end_due = 0;		/* "ruler end" was triggered: the stream ends with its pass */
static volatile int end_now = 0;		/* ...and that pass is over */
static volatile int wedged = 0;			/* the planted fault */
static volatile int cancelled = 0;
static volatile long rpos = 0;
static const unsigned char quad[4] = { 0, 1, 3, 2 };

static int pass_readings(void) { return 2 * 60 + 40 * lamp_patches; }

/* the moving ruler's code at sample s (CQ_WIRE_RULER) */
static unsigned char move_code(long s) {
	long n = (long)pass_readings() * MOVE_CLOCKS, k;
	const long step = MOVE_READINGS * MOVE_CLOCKS;
	if (s < n)
		k = s / step;
	else if (s < n + MOVE_PAUSE)
		k = (n - 1) / step + (ruler_trembles && s < n + MOVE_PAUSE - 100 ? (s / 2) % 2 : 0);
	else {
		long gone = (s - n - MOVE_PAUSE) / step;
		if (ruler_lost)
			gone = gone > ruler_lost ? gone - ruler_lost : 0;
		if (ruler_jump && gone == (n / step) / 2)
			gone++;				/* this step's code never came: two at once */
		k = (n - 1) / step - gone;
	}
	return quad[((k % 4) + 4) % 4];
}

static void hex(const unsigned char *b, int n) {
	int i;
	for (i = 0; i < n; i++)
		fprintf(stderr, "%02x", b[i]);
}

static int fake_control(icoms *p, int requesttype, int request, int value,
                        int index, unsigned char *rwbuf, int rwsize,
                        int *xferred, double tout) {
	(void)p; (void)value; (void)index;
	fprintf(stderr, "WIRE CTL %02x ", request & 0xff);
	if ((requesttype & IUSB_ENDPOINT_DIR_MASK) == IUSB_ENDPOINT_OUT)
		hex(rwbuf, rwsize);
	else
		fprintf(stderr, "in%d", rwsize);
	fprintf(stderr, "\n");
	fflush(stderr);
	if (uv_gone && stream_open && (request & 0xff) == 0xD4 && rwsize >= 14 && rwbuf[12] == 0x02)
		gone = 1;
	if (gone)
		return ICOM_USBW;
	if (wedged && (request & 0xff) == 0xD6) {	/* a light request: no answer */
		msec_sleep((int)(tout * 1000.0));
		return ICOM_TO;
	}
	if ((request & 0xff) == 0xD6 && rwsize == 4 && strcmp(red_fault, "ctl") == 0
	 && (((rwbuf[2] << 8) | rwbuf[3]) == 2990 || ((rwbuf[2] << 8) | rwbuf[3]) == 702) && stream_open) {
		msec_sleep((int)(tout * 1000.0));
		fprintf(stderr, "WIRE LIGHT-TIMEOUT request limit %d\n", (int)(tout * 1000.0 + 0.5));
		fflush(stderr);
		return ICOM_TO;
	}
	if (xferred != NULL)
		*xferred = rwsize;
	if ((requesttype & IUSB_ENDPOINT_DIR_MASK) != IUSB_ENDPOINT_OUT && rwbuf != NULL) {
		memset(rwbuf, 0, rwsize);
		if ((request & 0xff) == 0xD8 && rwsize >= 4) {	/* invented volts */
			rwbuf[0] = 0x02; rwbuf[1] = 0xd5; rwbuf[2] = 0x02; rwbuf[3] = 0xe1;
		}
	}
	if ((request & 0xff) == 0xD4 && rwsize >= 14) {
		int fl = (rwbuf[12] << 8) | rwbuf[13];
		last_flags = fl;
		if (stream_open && (fl & 0xff00) != 0 && !(fl & I1PRO2_MMF_RULER_END) && !wedged) {
			wedged = 1;			/* a lit trigger over the open stream (a dark one is recorded) */
			fprintf(stderr, "WIRE WEDGED\n");
			fflush(stderr);
		}
		if ((fl & I1PRO2_MMF_SCAN) && (fl & 0xff00) == 0x0200 && uv_clocks_off > 0
		 && the_m != NULL) {
			uv_clocks_off--;
			the_m->c_intclocks++;
		}
		if (fl & I1PRO2_MMF_SCAN) {
			scanning = 1;
			scan_total = scan_left = PASS_READINGS;
			if ((fl & 0xff00) == I1PRO2_MMF_LAMP) {	/* a lamp pass: patches or not */
				if (lamp_bad_first > 0) {
					lamp_bad_first--;
					scan_total = -1;
				} else if (lamp_patches > 0 && lamp_ok_left > 0) {
					lamp_ok_left--;
					scan_total = scan_left = 2 * 60 + 40 * lamp_patches;
				} else
					scan_total = -1;	/* flat: ArgyllCMS finds no patches */
				if (scan_total < 0)
					scan_left = PASS_READINGS;
			}
			else if ((fl & 0xff00) == 0x0200 && uv_readings > 0 && uv_taps-- > 0)
				scan_total = scan_left = uv_readings;	/* a tap */
			else if (ruler_moves)
				scan_total = scan_left = pass_readings();
		} else
			scanning = 0;
		if (fl & I1PRO2_MMF_RULER_START) {
			stream_open = 1;
			end_due = end_now = 0;
			cancelled = 0;
			mpos = 0;
		}
		if (fl & I1PRO2_MMF_RULER_END)
			end_due = 1;
	}
	return ICOM_OK;
}

static int fake_write(icoms *p, usb_cancelt *c, int ep, unsigned char *wbuf,
                      int wsize, int *bwritten, double tout) {
	(void)p; (void)c;
	fprintf(stderr, "WIRE WR %02x ", ep & 0xff);
	hex(wbuf, wsize);
	fprintf(stderr, "\n");
	fflush(stderr);
	if (gone) {
		*bwritten = 0;
		return ICOM_USBW;
	}
	if (wedged) {
		msec_sleep((int)(tout * 1000.0));
		*bwritten = 0;
		return ICOM_TO;
	}
	if ((ep & 0xff) == 0x03) {
		int us = stream_open ? open_us : closed_us;
		int packets = (wsize + 63) / 64, limit = (int)(tout * 1e6), take = packets;
		/* a red: its first step lights the red LEDs (0x09) */
		if (stream_open && wsize >= 702 && wbuf[12] == 0x09 && red_fault[0] != 0
		 && strcmp(red_fault, "ctl") != 0)
			take = strcmp(red_fault, "bulk") == 0 ? packets / 2 : 0;
		if (take < packets || packets * us > limit) {
			if (take > limit / us)
				take = limit / us;
			msec_sleep(limit / 1000);
			*bwritten = 0;
			fprintf(stderr, "WIRE LIGHT-TIMEOUT %d of %d limit %d\n", 64 * take, wsize,
			        (limit + 500) / 1000);
			fflush(stderr);
			return ICOM_TO;
		}
		msec_sleep(packets * us / 1000);
	}
	*bwritten = wsize;
	return ICOM_OK;
}

static void put16(unsigned char *b, int v) {
	if (v < 0) v = 0;
	if (v > 65535) v = 65535;
	b[0] = (unsigned char)(v >> 8);
	b[1] = (unsigned char)(v & 0xff);
}

/* one reading of NSEN values (6 shielded cells, then the 128 raw bins);
 * idx = the reading's place in a lamp pass with patches (-1: none) */
static void fill_reading(unsigned char *b, int idx) {
	int j, k, v, lv0 = 30000;
	if (ruler_moves && idx >= 0 && (last_flags & 0xff00) == 0x0200)
		idx = pass_readings() - 1 - idx;	/* the way back sees the same patches */
	if (idx >= 60 && lamp_patches > 0 && idx < 60 + 40 * lamp_patches) {
		int pt = (idx - 60) / 40;	/* paper, then 40 readings a patch, then paper */
		lv0 = (pt % 2) == 0 ? 6000 + 300 * (pt % 5) : 18000 + 500 * (pt % 3);
	}
	for (k = 0; k < 6; k++)
		put16(b + 2 * k, DARK_LEVEL);
	for (j = 0; j < NRAW; j++) {
		int lv = idx >= 0 && (j < alike_bins || j >= NRAW - alike_bins) ? 20000 : lv0;
		v = DARK_LEVEL;
		if ((last_flags & 0xff00) == 0x0100) {
			static unsigned int seed = 12345u;	/* a little noise, always the same */
			seed = seed * 1103515245u + 12345u;
			v += lv + (int)((seed >> 16) % 61u) - 30;	/* the lamp: flat, or patches */
		}
		else if ((last_flags & 0xff00) == 0x0300) {	/* the wavelength LED: a peak */
			double d = (j - WL_PEAK_RAW) / 4.0;
			v += (int)(20000.0 * exp(-0.5 * d * d));
		} else if ((last_flags & 0xff00) == 0x0200)
			v += ruler_moves ? (int)(9000.0 * lv / 30000.0) + 4 * (j % 7)
			                 : 400 + 4 * (j % 7);	/* the UV LED */
		put16(b + 2 * (6 + j), v);
	}
}

static void started(usb_cancelt *c) {	/* the read began: the trigger may go */
	if (c != NULL) {
		amutex_lock(c->cmtx);
		if (c->state == 0) {
			c->state = 1;
			amutex_unlock(c->condx);
		}
		amutex_unlock(c->cmtx);
	}
}

static int fake_read(icoms *p, usb_cancelt *c, int ep, unsigned char *buf,
                     int bsize, int *bread, double tout) {
	int i, n;
	(void)p; (void)tout;
	if (gone) {
		started(c);
		msec_sleep(5);
		*bread = 0;
		return cancelled ? ICOM_CANC : ICOM_USBR;
	}
	if ((ep & 0xff) == 0x85) {		/* the ruler stream: not printed */
		/* a read waits until the stream runs (the reader starts before its
		 * trigger), or until the close cancels it */
		while (!stream_open && !cancelled)
			msec_sleep(5);
		if (cancelled) {
			*bread = 0;
			return ICOM_CANC;
		}
		if (ruler_moves) {		/* the movement; the way back once its pass is over */
			long n = (long)pass_readings() * MOVE_CLOCKS;
			long before = (n + MOVE_PAUSE) / bsize * bsize, all = 2 * n + MOVE_PAUSE - 5;
			while (mpos >= before && !end_now && !cancelled && !gone)
				msec_sleep(5);
			if (cancelled) {
				*bread = 0;
				return ICOM_CANC;
			}
			for (i = 0; i < bsize && mpos < all; i++)
				buf[i] = move_code(mpos++);
			*bread = i;
			if (i == bsize)
				return ICOM_OK;
			stream_open = 0;
			end_due = end_now = 0;
			fprintf(stderr, "WIRE RULER END short\n");
			fflush(stderr);
			return ICOM_SHORT;
		}
		if (end_now) {
			stream_open = 0;
			end_due = end_now = 0;
			fprintf(stderr, "WIRE RULER END short\n");
			fflush(stderr);
			*bread = 0;
			return ICOM_SHORT;
		}
		for (i = 0; i < bsize; i++) {
			if ((i % 7) == 0)
				rpos++;
			buf[i] = quad[((rpos % 4) + 4) % 4];
		}
		*bread = bsize;
		msec_sleep(10);
		return ICOM_OK;
	}
	if ((ep & 0xff) == 0x82) {
		started(c);
		msec_sleep(20);			/* let the trigger thread send first */
	}
	fprintf(stderr, "WIRE RD %02x %d\n", ep & 0xff, bsize);
	fflush(stderr);
	memset(buf, 0, bsize);
	if ((ep & 0xff) != 0x82) {
		*bread = bsize;
		return ICOM_OK;
	}
	if (wedged) {					/* "Read less bytes ... than expected" */
		*bread = 0;
		return ICOM_SHORT;
	}
	if (short_at > 0 && presses == short_at && !scanning && (last_flags & 0xff00) == 0) {
		short_at = 0;				/* a planted fault: that press's dark read is short */
		fprintf(stderr, "WIRE SHORT-READ\n");
		fflush(stderr);
		*bread = 2 * NSEN;
		return ICOM_SHORT;
	}
	if (uv_timeout && scanning && (last_flags & 0xff00) == 0x0200) {
		scanning = 0;				/* no reading comes, and the stream runs on */
		end_due = 0;
		msec_sleep(500);
		fprintf(stderr, "WIRE UV-TIMEOUT\n");
		fflush(stderr);
		*bread = 0;
		return ICOM_TO;
	}
	n = bsize / (2 * NSEN);
	if (scanning) {
		if (n > scan_left)
			n = scan_left;
		scan_left -= n;
	}
	for (i = 0; i < n; i++)
		fill_reading(buf + i * 2 * NSEN, scanning && scan_total > 0
		             ? scan_total - scan_left - n + i : -1);
	*bread = n * 2 * NSEN;
	if (scanning && *bread < bsize) {	/* the button released: the pass is over */
		scanning = 0;
		if (end_due)
			end_now = 1;
		return ICOM_SHORT;
	}
	return ICOM_OK;
}

static int fake_wait_io(icoms *p, usb_cancelt *c) {
	(void)p;
	amutex_lock(c->condx);
	amutex_unlock(c->condx);
	return ICOM_OK;
}

static int fake_cancel_io(icoms *p, usb_cancelt *c) {
	(void)p;
	if (the_m != NULL && (c == &the_m->rd_sync || c == &the_m->sw_cancel))
		return ICOM_OK;		/* the driver's own tokens, not the ruler reader's */
	cancelled = 1;
	return ICOM_OK;
}

/* the instrument's button: "<scratch>/press" is one press */
static int button_thread(void *pp) {
	char path[1024];
	(void)pp;
	snprintf(path, sizeof(path), "%s/press", scratch);
	for (;;) {
		FILE *f = fopen(path, "rb");
		if (f != NULL) {
			fclose(f);
			remove(path);
			if (the_m != NULL) {
				fprintf(stderr, "WIRE PRESS\n");
				fflush(stderr);
				presses++;
				the_m->switch_count++;
			}
		}
		msec_sleep(20);
	}
	return 0;
}

/* the dual scan's factory tables (0x2f76 / 0x2f77): INVENTED numbers */
static double fake_kA[18], fake_kD[18];
static double *fake_get_doubles(struct _i1data *d, unsigned int *count, i1key key) {
	(void)d;
	*count = 18;
	if ((int)key == 0x2f77) return fake_kA;
	if ((int)key == 0x2f76) return fake_kD;
	return NULL;
}
static void fake_data_del(struct _i1data *d) { free(d); }

static double wlpoly1[4] = { 350.0, 3.1, 0.0, 0.0 };
static double wlpoly2[4] = { 350.0, 3.1, 0.0, 0.0 };
static double led_spec[50];
static double small_k = 1.0e-4;		/* CQ_WIRE_SMALLK: 1e-7, small enough to calculate M1 and M2 */
static double lin_identity[2] = { 0.0, 1.0 };

static void (*real_del)(inst *p) = NULL;

/* the close: the state the helper leaves the instrument in, then ArgyllCMS's own */
static void traced_del(inst *pp) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = (i1proimp *)p->m;
	if (m != NULL)
		fprintf(stderr, "WIRE STATE uv_en %d lit %d stream %s%s\n", m->uv_en,
		        i1pro2_cq_dual_uv_lit(p), stream_open ? "open" : "closed",
		        wedged ? " wedged" : "");
	fprintf(stderr, "WIRE CLOSE\n");
	fflush(stderr);
	the_m = NULL;
	real_del(pp);
}

static inst_code fake_init_coms(inst *pp, baud_rate br, flow_control fc, double tout) {
	(void)br; (void)fc; (void)tout;
	((i1pro *)pp)->gotcoms = 1;
	return inst_ok;
}

/* i1pro_imp_init's state at the end of an open, without the EEPROM read (as
 * spot_session_wire_test.c): the per-mode settings of i1pro_imp.c, invented
 * EEPROM values in their shape */
static inst_code fake_init_inst(inst *pp) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = (i1proimp *)p->m;
	int i, j;

	usb_init_cancel(&m->rd_sync);
	m->capabilities2 = I1PRO_CAP2_WL_LED | I1PRO_CAP2_UV_LED | I1PRO_CAP2_ZEB_RUL
	                 | I1PRO_CAP2_IND_LED;	/* 4.3.130: the lights can be asked for */
	m->serno = 987655;
	m->fwrev = 634;
	m->msec = msec_time();
	m->intclkp = m->intclkp2 = 36e-6;
	m->subclkdiv = 340;
	m->subclkdiv2 = 136;
	m->min_int_time = 139 * 36e-6;
	m->max_int_time = 4.5;
	m->nsen = NSEN;
	m->nraw = NRAW;
	m->nwav[0] = NWAV;
	m->nwav[1] = 0;
	m->wl_short[0] = 380.0;
	m->wl_long[0] = 730.0;
	m->highgain = 1.0;
	m->sens_target = 37000;
	m->sens_dark = 1500;
	m->sens_sat0 = 60000;
	m->sens_sat1 = 60000;
	m->maxpve = 0xffff;
	m->scan_toll_ratio = 1.0;	/* ArgyllCMS's default (no -Y T) */
	m->nlin0 = m->nlin1 = 2;
	m->lin0 = m->lin1 = lin_identity;
	m->wl_cal_inttime = 16104 * 36e-6;
	m->wl_cal_min_level = 100.0;
	m->wl_cal_fwhm = 20.0;
	m->wl_cal_fwhm_tol = 1000.0;
	m->wl_err_max = 20.0;
	for (i = 0; i < 50; i++) {
		double d = (i - 20.0) / 4.0;
		led_spec[i] = 1.0 * exp(-0.5 * d * d);
	}
	m->wl_led_spec = led_spec;
	m->wl_led_count = 50;
	m->wl_led_ref_off = 40.0;
	m->wlpoly1 = wlpoly1;
	m->wlpoly2 = wlpoly2;
	m->white_ref[0] = dvectorz(0, NWAV - 1);
	m->emis_coef[0] = dvectorz(0, NWAV - 1);
	for (j = 0; j < NWAV; j++) {
		m->white_ref[0][j] = 1.0;
		m->emis_coef[0][j] = 0.02 * (j < 2 ? 0.15 : (j >= 22 && j < 28 ? 1.5 : 1.0));
	}
	m->straylight[0] = dmatrixz(0, NWAV - 1, 0, NWAV - 1);
	for (j = 0; j < NWAV; j++)
		m->straylight[0][j][j] = 1.0;
	for (j = 0; j < 18; j++) {
		fake_kA[j] = j >= 3 ? small_k * (1.0 + 0.05 * j) : 0.0;
		fake_kD[j] = j >= 3 ? 1.6 * fake_kA[j] : 0.0;
	}
	m->data = (struct _i1data *)calloc(1, sizeof(struct _i1data));
	m->data->get_doubles = fake_get_doubles;
	m->data->del = fake_data_del;

	for (i = 0; i < i1p_no_modes; i++) {
		i1pro_state *s = &m->ms[i];
		s->mode = i;
		s->targoscale = 1.0;
		s->targmaxitime = 2.0;
		s->targoscale2 = 0.15;
		s->gainmode = 0;
		s->inttime = 0.5;
		s->lamptime = 0.5;
		s->wl_led_off = m->wl_led_ref_off;
		s->dark_data = dvectorz(-1, NRAW - 1);
		s->dark_data2 = dvectorz(-1, NRAW - 1);
		s->dark_data3 = dvectorz(-1, NRAW - 1);
		s->dark_data4 = dvectorz(-1, NRAW - 1);
		s->cal_factor[0] = dvectorz(0, NWAV - 1);
		s->cal_factor[1] = dvectorz(0, 0);
		s->white_data = dvectorz(-1, NRAW - 1);
		s->idark_data = dmatrixz(0, 3, -1, NRAW - 1);
		s->idark_int_time[0] = s->idark_int_time[2] = m->min_int_time;
		s->idark_int_time[1] = s->idark_int_time[3] = 4.0;
		s->want_calib = 1;
		s->want_dcalib = 1;
	}
	{	/* i1p_refl_spot (i1pro_imp.c) */
		i1pro_state *s = &m->ms[i1p_refl_spot];
		s->targoscale = 1.0;
		s->reflective = 1;
		s->adaptive = 1;
		s->inttime = 0.02366;
		s->dark_int_time = s->inttime;
		s->dadaptime = 0.10;
		s->wadaptime = 0.10;
		s->lamptime = 0.25;
		s->dcaltime = 0.05;
		s->wcaltime = 0.05;
		s->dreadtime = 0.05;
		s->wreadtime = 0.05;
		s->maxscantime = 0.0;
	}
	{	/* i1p_refl_scan */
		i1pro_state *s = &m->ms[i1p_refl_scan];
		s->reflective = 1;
		s->scan = 1;
		s->adaptive = 1;
		s->inttime = m->min_int_time;
		s->dark_int_time = s->inttime;
		s->targoscale = 0.25;
		s->lamptime = 0.5;
		s->dadaptime = 0.10;
		s->wadaptime = 0.10;
		s->dcaltime = 0.5;
		s->wcaltime = 2.5;
		s->dreadtime = 0.10;
		s->wreadtime = 0.10;
		s->maxscantime = 20.0;
	}
	m->mmode = i1p_refl_spot;
	if (i1pro_compute_wav_filters(p, 0, 0) != I1PRO_OK
	 || i1pro_compute_wav_filters(p, 0, 1) != I1PRO_OK)
		return inst_internal_error;
	p->inited = 1;
	p->cap &= ~inst_mode_highres;	/* no high-resolution tables (as the spot test) */
	the_m = m;
	if (new_athread(button_thread, NULL) == NULL)
		return inst_internal_error;
	return inst_ok;
}

/* CQ_WIRE_PRESS_LATE: the helper's own callback, and the press just before it */
static inst_code (*real_ui)(void *cntx, inst_ui_purp purp) = NULL;
static inst *the_inst = NULL;
static inst_code late_press_ui(void *cntx, inst_ui_purp purp) {
	static int calls = 0;
	if (press_late && purp == inst_armed && the_m != NULL && stream_open
	 && i1pro2_cq_dual_phase(the_inst) == CQ_DUAL_PHASE_UV && ++calls == 3) {
		msec_sleep(700);		/* the light is due 0.55 s after the lamp pass */
		fprintf(stderr, "WIRE PRESS\n");
		fflush(stderr);
		presses++;
		the_m->switch_count++;
		press_late = 0;
	}
	return real_ui(cntx, purp);
}

inst *cq_test_new_inst(a1log *log, inst_code (*uicallback)(void *cntx, inst_ui_purp purp),
                       void *cntx) {
	static icompath path;
	inst *p;
	memset(&path, 0, sizeof(path));
	path.name = "fake i1Pro 2 (dual_strip_wire_test)";
	path.dtype = instI1Pro2;
	path.dctype = icomt_usb | icomt_instrument;
	real_ui = uicallback;
	if ((p = new_inst(&path, 0, log, late_press_ui, cntx)) == NULL)
		return NULL;
	the_inst = p;
	p->icom->usb_control = fake_control;
	p->icom->usb_write = fake_write;
	p->icom->usb_read = fake_read;
	p->icom->usb_wait_io = fake_wait_io;
	p->icom->usb_cancel_io = fake_cancel_io;
	p->init_coms = fake_init_coms;
	p->init_inst = fake_init_inst;
	real_del = p->del;
	p->del = traced_del;
	return p;
}

int main(int argc, char *argv[]) {
	int i, k;
	char *hargv[64];
	if (argc < 3) {
		fprintf(stderr, "usage: dual_strip_wire_test <scratch> -- <helper args>\n");
		return 2;
	}
	scratch = argv[1];
	if (getenv("CQ_WIRE_LAMP_PATCHES") != NULL)
		lamp_patches = atoi(getenv("CQ_WIRE_LAMP_PATCHES"));
	if (getenv("CQ_WIRE_SHORT_AT") != NULL)
		short_at = atoi(getenv("CQ_WIRE_SHORT_AT"));
	if (getenv("CQ_WIRE_UV_READINGS") != NULL)
		uv_readings = atoi(getenv("CQ_WIRE_UV_READINGS"));
	if (getenv("CQ_WIRE_ALIKE") != NULL)
		alike_bins = atoi(getenv("CQ_WIRE_ALIKE"));
	if (getenv("CQ_WIRE_SMALLK") != NULL)
		small_k = 1.0e-7;
	if (getenv("CQ_WIRE_UV") != NULL && strcmp(getenv("CQ_WIRE_UV"), "timeout") == 0)
		uv_timeout = 1;
	if (getenv("CQ_WIRE_UV") != NULL && strcmp(getenv("CQ_WIRE_UV"), "gone") == 0)
		uv_gone = 1;
	if (getenv("CQ_WIRE_UV_TAPS") != NULL)
		uv_taps = atoi(getenv("CQ_WIRE_UV_TAPS"));
	if (getenv("CQ_WIRE_UV_CLOCKS") != NULL)
		uv_clocks_off = atoi(getenv("CQ_WIRE_UV_CLOCKS"));
	if (getenv("CQ_WIRE_RED") != NULL)
		red_fault = getenv("CQ_WIRE_RED");
	if (getenv("CQ_WIRE_RULER") != NULL && lamp_patches > 0) {
		ruler_moves = 1;
		ruler_lost = strncmp(getenv("CQ_WIRE_RULER"), "lost", 4) == 0
		             ? atoi(getenv("CQ_WIRE_RULER") + 4) : 0;
		ruler_jump = strcmp(getenv("CQ_WIRE_RULER"), "jump") == 0;
		ruler_trembles = strcmp(getenv("CQ_WIRE_RULER"), "tremble") == 0;
	}
	if (getenv("CQ_WIRE_PRESS_LATE") != NULL)
		press_late = 1;
	if (getenv("CQ_WIRE_OPEN_US") != NULL)
		open_us = atoi(getenv("CQ_WIRE_OPEN_US"));
	if (getenv("CQ_WIRE_CLOSED_US") != NULL)
		closed_us = atoi(getenv("CQ_WIRE_CLOSED_US"));
	if (getenv("CQ_WIRE_LAMP_BAD_FIRST") != NULL)
		lamp_bad_first = atoi(getenv("CQ_WIRE_LAMP_BAD_FIRST"));
	if (getenv("CQ_WIRE_LAMP_OK") != NULL)
		lamp_ok_left = atoi(getenv("CQ_WIRE_LAMP_OK"));
#ifdef NT
	_putenv_s("XDG_CACHE_HOME", argv[1]);
#else
	setenv("XDG_CACHE_HOME", argv[1], 1);
#endif
	for (i = 2; i < argc && strcmp(argv[i], "--") != 0; i++)
		;
	k = 0;
	hargv[k++] = "chromiq-chartread";
	for (i++; i < argc && k < 63; i++)
		hargv[k++] = argv[i];
	hargv[k] = NULL;
	return cq_helper_main(k, hargv);
}
