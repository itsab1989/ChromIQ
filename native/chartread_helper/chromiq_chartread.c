
/* Spectrometer/Colorimeter target test chart reader */

/* 
 * Argyll Color Management System
 *
 * Author: Graeme W. Gill
 * Date:   4/10/96
 *
 * Copyright 1996 - 2013, Graeme W. Gill
 * All rights reserved.
 *
 * This material is licenced under the GNU AFFERO GENERAL PUBLIC LICENSE Version 3 :-
 * see the License.txt file for licencing details.
 */

/* This program reads a reflective or transmissive print target chart */
/* using a spectrometer or colorimeter. */

/* TTBD
 *
 *  Should add more detailed usage() messages.
 *
 *  When there is a strip misread, should offer the option
 *	of skipping the strip.
 *
 *	Should add an -X [xl] mode that reads a simple list of readings
 *  from a file.
 *
 *	Someone reported that XY mode (spectroscan) didn't work for one paper
 *  orientation ??
 *
 *  Should fix XY chart read to also allow interruption/save/resume,
 *  just like the strip reading code.
 *
 *	Should add verbose option to print average & max DE to expected value
 *  for each patch/strip read.
 *
 */
 
/*
 * Nomencalture:
 *
 *	Largely due to how the strip readers name things, the following terms
 *  are used for how patches are grouped:
 *
 *  Step:   One test patch in a pass, usually labelled with a number.
 *  Pass:	One row of patches in a strip. A pass is usually labeled
 *          with a unique alphabetic label. 
 *  Strip:  A group of passes that can be read by a strip reader.
 *          For an XY instrument, the strip is a complete sheet, and
 *          a each pass is one column. The rows of an XY chart are
 *          the step numbers within a pass.
 *  Sheet:  One sheet of paper, containing full and partial strips.
 *          For an XY instrument, there will be only one strip per sheet.
 *           
 */

#undef DEBUG

#define COMPORT 1		/* Default com port 1..4 */

#undef TEST_EVENT_CALLBACK	/* [und] Test code - report async event callbacks, and implement  */
							/*       beep prompt there. */

#undef USESTRDELTA		/* [Und] Use patch delta's for correlation rather than match DE */
						/* Doesn't seem to work as well. Why ? */

/* Arbitrary thresholds. Good seems about 15-35, bad 95-130 */
#define ACC_WERR_TH 30.0	/* Worst patch in best row dE warning threshold with accurate ref. */
#define WERR_TH 95.0		/* Worst patch in best row dE warnign threshold */

#ifdef __MINGW32__
# define WINVER 0x0500
#endif

#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <sys/types.h>
#include <time.h>
#include <ctype.h>
#include <string.h>
#include <errno.h>
#ifndef SALONEINSTLIB
#include "copyright.h"
#include "aconfig.h"
#include "numlib.h"
#include "conv.h"
#include "xicc.h"
#include "ui.h"
#include "icc.h"
#else /* SALONEINSTLIB */
#include "sa_config.h"
#include "numsup.h"
#include "cgats.h"
#include "rspl1.h"
#include "xspect.h"
#include "xcolorants.h"
#include "xcal.h"
#include "conv.h"
#include "sa_conv.h"
#endif /* SALONEINSTLIB */
#include "cgats.h"
#include "insttypes.h"
#include "icoms.h"
#include "inst.h"
#include "ccmx.h"
#include "ccss.h"
#ifndef SALONEINSTLIB
#include "dispwin.h"
#include "ccast.h"
#include "dispsup.h"
#endif /* !SALONEINSTLIB */
#include "alphix.h"
#include "sort.h"
#include "instappsup.h"

#include <stdarg.h>

#if defined (NT)
#include <conio.h>
#endif


#ifdef DEBUG
# pragma message("######### DEBUG enabled !!!!! ########")
#endif

#ifdef NEVER    /* Not currently used */

/* Convert control chars to ^[A-Z] notation in a string */
static char *
fix_asciiz(char *s) {
	static char buf [200];
	char *d;
	for(d = buf; ;) {
		if (*s < ' ' && *s > '\000') {
			*d++ = '^';
			*d++ = *s++ + '@';
		} else
		*d++ = *s++;
		if (s[-1] == '\000')
			break;
	}
	return buf;
}
#endif /* NEVER */

/* Return the normal Delta E, given two 100 scaled XYZ values */
static double xyzLabDE(double ynorm, double *pat, double *ref) {
	int i;
	double Lab1[3];
	double Lab2[3];

	for (i = 0; i < 3; i++) {
		Lab1[i] = ynorm * pat[i]/100.0;
		Lab2[i] = ref[i]/100.0;
	}

	icmXYZ2Lab(&icmD50, Lab1, Lab1);
	icmXYZ2Lab(&icmD50, Lab2, Lab2);

	return icmLabDE(Lab1, Lab2);
}

#ifdef USESTRDELTA
/* Return the -ve correlation of the delta E's between steps */
static double xyzLabcorr(double *pat0, double *ref0,
                         double *pat1, double *ref1) {
	double p0[3], p1[3], pd[3];
	double r0[3], r1[3], rd[3];

	icmXYZ2Lab(&icmD50, p0, pat0);
	icmXYZ2Lab(&icmD50, p1, pat1);
	ICMSUB3(pd, p0, p1);
	icmXYZ2Lab(&icmD50, r0, ref0);
	icmXYZ2Lab(&icmD50, r1, ref1);
	ICMSUB3(rd, r0, r1);

	return -icmDot3(rd, pd);
}
#endif

/* A chart read color structure. */
/* This can hold all representations simultaniously */
typedef struct {
	char *id;					/* Id string (e.g. "1") */
	char *loc;					/* Location string (e.g. "A1") */
	int loci;					/* Location integer = pass * 256 + step */

	int n;						/* Number of colorants */
	double dev[ICX_MXINKS];		/* Value of colorants */
	double eXYZ[3];				/* Expected XYZ values (100.0 scale for ref.) */

	int rr;						/* nz if reading read (used for tracking unread patches) */

	inst_meas_type mtype;		/* Measurement type */
	inst_meas_cond mcond;		/* Measurement conditions */
	double XYZ[3];				/* Colorimeter readings (100.0 scale for ref.) */

	xspect sp;					/* Spectrum. sp.spec_n > 0 if valid, 100 scaled for ref. */
} chcol;

/* ============ ChromIQ extensions (issue #126) ============ */
/* All fork additions live between CHROMIQ_EXT markers or in cq_* helpers;
 * with neither --json nor --replay nor --autosave given, behaviour is
 * identical to stock chartread, except for one thing stock chartread cannot
 * do at all: a chart ChromIQ's layout engine printed with its pre-4.3.3-beta.7
 * labels is read as printed (cq_legacy_pattern). --caps prints what this
 * build can do as one JSON line and exits. */
#define CHROMIQ_EXT 1
#include "chromiq_ext.h"
#include "chromiq_usbwatch.h"	/* CHROMIQ_EXT 4.3.36: which USB step failed */

/* CHROMIQ_EXT: ChromIQ owns measurement sound (#131, Knut 2026-07-26).
 *
 * ArgyllCMS beeps from inside the reading code. Those beeps are not ChromIQ's:
 * they ignore the "Play sounds during measurement" switch, they are not in the
 * Preferences list, they sounded over ChromIQ's own cue when a strip failed,
 * and pressing a button in the failure window produced a second, unasked-for
 * beep. So they were silenced here in JSON mode at first. THEY ARE NOT ANY MORE
 * (2026-08-15, #148): both are heard, see the second comment below.
 *
 * The wrappers are defined BEFORE the macros so they can still reach the real
 * functions; the macros then redirect every call site in this file.
 */
static void cq_beep_good(void) { good_beep(); }
static void cq_beep_bad(void)  { bad_beep(); }
static void cq_beep_norm(void) { normal_beep(); }
/* CHROMIQ_EXT (#148): ArgyllCMS's own beeps play in JSON mode too.
 *
 * These were gated behind `!cq_json` in beta.34 so that ChromIQ's sound layer
 * would be the only source and a failed strip could not play an Argyll beep
 * instead of the user's chosen clip. Knut has ruled that back out (2026-08-14,
 * option C): the reader's beeps and ChromIQ's sounds are BOTH to play, because
 * they are not the same cue and never were. His words:
 *
 *   "A read confirmation is NOT the same thing as clicking the instrument
 *    button. The confirmation comes after the reading has happened. The button
 *    click sound comes as a confirmation that I want to start reading and the
 *    system is now ready for me to start ... This sound is not part of the
 *    ChromIQ sounds and has previously worked fine."
 *
 * Note that the ready-to-scan cue he is describing does not come through here
 * at all — the instrument driver raises it directly (i1pro_imp.c:3202,
 * munki_imp.c:2323), and it was never gated by this macro. These three are
 * chartread's own good/bad/normal beeps, and they are simply restored. */
#define good_beep()   cq_beep_good()
#define bad_beep()    cq_beep_bad()
#define normal_beep() cq_beep_norm()

/* Per-row auto-ID eligibility for fixed-order charts (F7-R). Computed once
 * from the chart's expected values; NULL when unused. */
static int *cq_row_elig = NULL;		/* row identity distinguishable from all others */
static int *cq_row_bidi = NULL;		/* row direction distinguishable from its reverse */

/* Everything cq_write_ti3_atomic() needs to re-run save_ti3() mid-session.
 * Filled in by main() right before read_strips() when autosave is on. */
static struct {
	int enabled;
	instType *atype;
	int displ, trans;
	xcalstd *ucalstd;
	inst_opt_filter fe;
	int dolab;
	int npat;
	int nchan;
	chcol *cols;
	int wpat;
	char *outname;
	cgats *ocg;
} cq_sctx;
/* ========================================================= */

/* Convert a base 62 character into a number */
/* (This is used for converting the PASSES_IN_STRIPS string */
/* (Could convert this to using an alphix("0-9A-Za-Z")) */
static int b62_int(char *p) {
	int cv, rv;

	cv = *p;
	if (cv == '\000')
		rv = 0;
	else if (cv <= '9')
		rv = cv - '0';
	else if (cv <= 'Z')
		rv = cv - 'A' + 10;
	else
		rv = cv - 'a' + 36;
	return rv;
}


/* And save the current results */
static void save_ti3(
	instType atype,			/* Instrument used to read the chart */
	int displ,				/* 1 = Use display emissive mode, 2 = display bright rel. */
							/* 3 = display white rel. */
	int trans,				/* Use transmission mode */
	xcalstd ucalstd,		/* X-Rite calibration standard actually used */
	inst_opt_filter fe,		/* Optional filter */
	int dolab,				/* 1 = Save CIE as Lab, 2 = Save CIE as XYZ and Lab */
	int npat,				/* Total valid patches */
	int nchan,				/* Number of device chanels */
	chcol *cols,			/* Internal storage of all the patch colors */
	int wpat,				/* Set to index of white patch for display */
	char *outname,			/* Output cgats file base name */
	cgats *ocg				/* output cgats structure */
) {
	int i, j;
	int nrpat;				/* Number of read patches */
	int vpix = 0;			/* Valid patch index, if nrpatch > 0 */
	int nsetel = 0;
	double nn[3] = { 1.0, 1.0, 1.0 };
	cgats_set_elem *setel;	/* Array of set value elements */

	/* Note what instrument the chart was read with */
	/* (CHROMIQ_EXT: guarded so per-strip autosave can call save_ti3 */
	/*  repeatedly without duplicating keywords/fields — a no-op guard */
	/*  for the stock single call at the end of a session.) */
	if (ocg->find_kword(ocg, 0, "TARGET_INSTRUMENT") < 0)
		ocg->add_kword(ocg, 0, "TARGET_INSTRUMENT", inst_name(atype) , NULL);

	/* X-Rite calibration standard (If reflective mode) */
	if (displ == 0 && trans == 0 && ucalstd != xcalstd_none
	 && ocg->find_kword(ocg, 0, "DEVCALSTD") < 0)
		ocg->add_kword(ocg, 0, "DEVCALSTD",xcalstd2str(ucalstd), NULL);

	if (ocg->find_kword(ocg, 0, "INSTRUMENT_FILTER") < 0) {
		if (fe == inst_opt_filter_pol)
			ocg->add_kword(ocg, 0, "INSTRUMENT_FILTER", "POLARIZED", NULL);
		else if (fe == inst_opt_filter_D65)
			ocg->add_kword(ocg, 0, "INSTRUMENT_FILTER", "D65", NULL);
		else if (fe == inst_opt_filter_UVCut)
			ocg->add_kword(ocg, 0, "INSTRUMENT_FILTER", "UVCUT", NULL);
	}

	/* Count patches actually read */
	for (nrpat = i = 0; i < npat; i++) {
		if (cols[i].rr) {
			vpix = i;
			nrpat++;
		}
	}

	/* If we've used a display white relative mode, record the absolute white */
	if (displ == 2 || displ == 3) {
		char buf[100];

		if (cols[wpat].rr == 0) {
			error("Can't compute white Y relative display values without reading a white test patch");
		}
		sprintf(buf,"%f %f %f", cols[wpat].XYZ[0], cols[wpat].XYZ[1], cols[wpat].XYZ[2]);
		ocg->add_kword(ocg, 0, "LUMINANCE_XYZ_CDM2",buf, NULL);

		/* Normalise to white Y 100 */
		if (displ == 2) {
			nn[0] = 100.0 / cols[wpat].XYZ[1];
			nn[1] = 100.0 / cols[wpat].XYZ[1];
			nn[2] = 100.0 / cols[wpat].XYZ[1];
		/* Normalise to the white point */
		} else {
			nn[0] = 100.0 * icmD50.X / cols[wpat].XYZ[0];
			nn[1] = 100.0 * icmD50.Y / cols[wpat].XYZ[1];
			nn[2] = 100.0 * icmD50.Z / cols[wpat].XYZ[2];
		}
	}

	nsetel += 1;		/* For id */
	nsetel += 1;		/* For loc */
	nsetel += nchan;	/* For device values */
	nsetel += 3;		/* For XYZ or Lab */
	if (dolab == 2)
		nsetel += 3;	/* For XYZ and Lab */

	/* If we have spectral information, output it too */
	if (nrpat > 0 && cols[vpix].sp.spec_n > 0) {
		char buf[100];

		nsetel += cols[vpix].sp.spec_n;		/* Spectral values */
		/* (CHROMIQ_EXT: keyword/field guards for repeated autosave calls) */
		if (ocg->find_kword(ocg, 0, "SPECTRAL_BANDS") < 0) {
			sprintf(buf,"%d", cols[vpix].sp.spec_n);
			ocg->add_kword(ocg, 0, "SPECTRAL_BANDS",buf, NULL);
			sprintf(buf,"%f", cols[vpix].sp.spec_wl_short);
			ocg->add_kword(ocg, 0, "SPECTRAL_START_NM",buf, NULL);
			sprintf(buf,"%f", cols[vpix].sp.spec_wl_long);
			ocg->add_kword(ocg, 0, "SPECTRAL_END_NM",buf, NULL);

			/* Generate fields for spectral values */
			for (i = 0; i < cols[vpix].sp.spec_n; i++) {
				int nm;

				/* Compute nearest integer wavelength */
				nm = (int)(cols[vpix].sp.spec_wl_short + ((double)i/(cols[vpix].sp.spec_n-1.0))
				            * (cols[vpix].sp.spec_wl_long - cols[vpix].sp.spec_wl_short) + 0.5);

				sprintf(buf,"SPEC_%03d",nm);
				ocg->add_field(ocg, 0, buf, r_t);
			}
		}
	}

	if ((setel = (cgats_set_elem *)malloc(sizeof(cgats_set_elem) * nsetel)) == NULL)
		error("Malloc failed!");

	/* Overwrite any existing sets */
	ocg->t[0].nsets = 0;

	/* Write out the patch info to the output CGATS file */
	for (i = 0; i < npat; i++) {
		int k = 0;

		if (cols[i].rr == 0					/* If this patch wasn't read */
		 || strcmp(cols[i].id, "0") == 0)	/* or it is a padding patch. */
			continue;			/* Skip it */

		setel[k++].c = cols[i].id;
		setel[k++].c = cols[i].loc;
		
		for (j = 0; j < nchan; j++)
			setel[k++].d = 100.0 * cols[i].dev[j];

		if (dolab == 0 || dolab == 2) {
			setel[k++].d = cols[i].XYZ[0] * nn[0];
			setel[k++].d = cols[i].XYZ[1] * nn[1];
			setel[k++].d = cols[i].XYZ[2] * nn[2];
		}
		if (dolab == 1 || dolab == 2) {
			double lab[3];
			double xyz[3];

			xyz[0] = cols[i].XYZ[0] * nn[0]/100.0;
			xyz[1] = cols[i].XYZ[1] * nn[1]/100.0;
			xyz[2] = cols[i].XYZ[2] * nn[2]/100.0;
			icmXYZ2Lab(&icmD50, lab, xyz);
			setel[k++].d = lab[0];
			setel[k++].d = lab[1];
			setel[k++].d = lab[2];
		}

		/* Check that the spectral matches, in case we're resuming */
		if (   cols[i].sp.spec_n != cols[vpix].sp.spec_n
			|| fabs(cols[i].sp.spec_wl_short - cols[vpix].sp.spec_wl_short) > 0.01
			|| fabs(cols[i].sp.spec_wl_long - cols[vpix].sp.spec_wl_long) > 0.01 ) {
			error("The resumed spectral type seems to have changed!");
		}

		for (j = 0; j < cols[i].sp.spec_n; j++) {
			setel[k++].d = cols[i].sp.spec[j];
		}

		ocg->add_setarr(ocg, 0, setel);
	}

	free(setel);

	if (ocg->write_name(ocg, outname))
		error("Write error : %s",ocg->e.m);
}

/* ============ ChromIQ extensions (issue #126) ============ */

/* Write the current readings to the .ti3 atomically: save_ti3() into a
 * temp file, then rename over the real name (outname already carries the
 * .ti3 extension). chartread's own -r resume machinery consumes exactly
 * this file, so an interrupted session can always continue from the last
 * accepted strip. */
static void cq_cond_write(const char *mainfile);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
static void cq_cond_commit(void);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */

static void cq_write_ti3_atomic(void) {
	char tmpname[MAXNAMEL+20], realname[MAXNAMEL+20];
	int i, nrpat = 0;
	char esc[512];

	if (!cq_sctx.enabled)
		return;

	snprintf(realname, sizeof(realname), "%s", cq_sctx.outname);
	snprintf(tmpname, sizeof(tmpname), "%s.cqtmp", cq_sctx.outname);

	save_ti3(*cq_sctx.atype, cq_sctx.displ, cq_sctx.trans, *cq_sctx.ucalstd,
	         cq_sctx.fe, cq_sctx.dolab, cq_sctx.npat, cq_sctx.nchan,
	         cq_sctx.cols, cq_sctx.wpat, tmpname, cq_sctx.ocg);
	/* CHROMIQ_EXT: M0/M1/M2 (Beta): the two condition files, written from
	 * the main file before it is renamed into place. Nothing at all
	 * without --condition-dir. */
	cq_cond_write(tmpname);

	{
		int rc = 0;
		unsigned long oserr = 0;
#ifdef NT
		/* ONE ATOMIC REPLACE, WITH A SHORT RETRY (M3, jctay 2026-10-20).
		 * This used to be remove(realname) and then rename(): two steps, so
		 * a rename refused after the remove left NO .ti3 at all and every
		 * strip only in the .cqtmp, and a failure was reported and the
		 * session went on. MoveFileEx(REPLACE_EXISTING) replaces in one
		 * step on NTFS (what Python's os.replace does); a virus scanner or
		 * the indexer holding the fresh file for a moment (sharing / lock
		 * violation, access denied) is waited out for up to ~1 s. The ANSI
		 * call, like the rename() and fopen() it sits beside. If it still
		 * fails, the .cqtmp is KEPT (it holds every accepted strip) and the
		 * error names it, so the app can say so and a resume can use it. */
		int tries;
		rc = -1;
		for (tries = 0; tries < 10; tries++) {
			if (MoveFileExA(tmpname, realname,
			                MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
				rc = 0;
				break;
			}
			oserr = (unsigned long)GetLastError();
			if (oserr != ERROR_SHARING_VIOLATION && oserr != ERROR_LOCK_VIOLATION
			 && oserr != ERROR_ACCESS_DENIED)
				break;
			Sleep(100);
		}
#else
		/* POSIX rename() replaces atomically. */
		if (rename(tmpname, realname) != 0) {
			rc = -1;
			oserr = (unsigned long)errno;
		}
#endif
		if (rc != 0) {
			char esc_tmp[512];
			cq_json_escape(esc, sizeof(esc), realname);
			cq_json_escape(esc_tmp, sizeof(esc_tmp), tmpname);
			cq_emit_raw("{\"event\":\"error\",\"kind\":\"autosave_rename\","
			            "\"detail\":\"%s\",\"temp\":\"%s\",\"code\":%lu}",
			            esc, esc_tmp, oserr);
			return;		/* the old pair stays: it is the on-disk main's */
		}
	}
	/* CHROMIQ_EXT: M0/M1/M2 (Beta): only now, with the new main in place,
	 * is the pair this session wrote before removed. */
	cq_cond_commit();

	for (i = 0; i < cq_sctx.npat; i++)
		if (cq_sctx.cols[i].rr)
			nrpat++;

	cq_json_escape(esc, sizeof(esc), realname);
	cq_emit_raw("{\"event\":\"saved\",\"path\":\"%s\",\"read_patches\":%d}",
	            esc, nrpat);
}

/* Mean Lab distance between the expected values of two rows, optionally
 * taking the second row reversed. */
static double cq_row_dist(chcol **scols, int stipa, int r, int s, int rev) {
	double sum = 0.0;
	int i;
	for (i = 0; i < stipa; i++) {
		double lab1[3], lab2[3], xyz1[3], xyz2[3];
		int si = rev ? stipa - 1 - i : i;
		int j;
		for (j = 0; j < 3; j++) {
			xyz1[j] = scols[r * stipa + i]->eXYZ[j] / 100.0;
			xyz2[j] = scols[s * stipa + si]->eXYZ[j] / 100.0;
		}
		icmXYZ2Lab(&icmD50, lab1, xyz1);
		icmXYZ2Lab(&icmD50, lab2, xyz2);
		sum += icmLabDE(lab1, lab2);
	}
	return sum / (double)stipa;
}

/* F7-R: how far apart must two rows be (mean Lab dE of their expected
 * values) before we trust auto row identification on a FIXED-ORDER chart?
 * Randomised charts stay on chartread's native behaviour. 8.0 is
 * deliberately conservative: gray ramps land at 0-2 (ineligible, honest
 * "not verifiable"), shuffled rows at 25+ (eligible). Warnings-only either
 * way — a reading is never rejected automatically. */
#define CQ_ELIG_TH 8.0

/* R1 (4.3.39): how much better a row's own fit must be one way round than
 * the other before a reading filed under that row takes the row's own
 * direction instead of the best row's (see the row loop in read_strips). */
#define CQ_OWN_DIR_RATIO 0.5

static void cq_compute_row_eligibility(chcol **scols, int stipa, int totpa) {
	int r, s;

	if ((cq_row_elig = (int *)calloc(totpa, sizeof(int))) == NULL
	 || (cq_row_bidi = (int *)calloc(totpa, sizeof(int))) == NULL)
		error("Malloc failed!");

	for (r = 0; r < totpa; r++) {
		double mind = 1e60;
		for (s = 0; s < totpa; s++) {
			double d;
			if (s != r) {
				d = cq_row_dist(scols, stipa, r, s, 0);
				if (d < mind) mind = d;
			}
			d = cq_row_dist(scols, stipa, r, s, 1);	/* every row reversed */
			if (s == r)
				cq_row_bidi[r] = d >= CQ_ELIG_TH;
			if (d < mind) mind = d;
		}
		cq_row_elig[r] = mind >= CQ_ELIG_TH;
	}
}

/* CHROMIQ_EXT (4.3.129): THE CHART'S ESTIMATE IS UNDER D65, THE READINGS ARE
 * UNDER D50. targen's estimate for RGB (and white) charts is an sRGB display's
 * XYZ at D65; upstream compares it with D50 readings as they are, which makes
 * every blue patch look far off. With --expected-d65 the expected colours are
 * Bradford-adapted to D50 for the two questions about a reading (the row
 * recognition and the unexpected response, strip and patch) and for the
 * direction of a moved strip. ChromIQ gives the option only for a chart whose
 * values it knows to be D65 (measurement_report.chart_design_is_d65): a CMYK
 * chart, and one made from a profile, holds D50 already.
 * NOT CONVERTED, on purpose: what the JSON events carry (the app converts for
 * itself), the rows' distance from each other (cq_row_dist, no reading in
 * it), the misalignment net and the margin tolerance (their limits were set
 * on the values as they are; the app's own twins convert). */
static int cq_expected_d65 = 0;

static double *cq_expected(double out[3], const double in[3]) {
	static const double br[3][3] = {
		{  1.0478112, 0.0228866, -0.0501270 },
		{  0.0295424, 0.9904844, -0.0170491 },
		{ -0.0092345, 0.0150436,  0.7521316 }
	};
	int i;
	for (i = 0; i < 3; i++)
		out[i] = !cq_expected_d65 ? in[i]
		       : br[i][0] * in[0] + br[i][1] * in[1] + br[i][2] * in[2];
	return out;
}

/* CHROMIQ_EXT (4.3.129): one patch far from an estimate says little: a
 * saturated ink does it on a good print. Upstream asks from 95 on the worst
 * patch; now the strip as a whole must be far off too. 981 real prints of RGB
 * charts, 346,000 right strips of 6 to 30 patches: 8.7 % asked about before
 * (16 % at 30 patches), 0.005 % with the conversion and both limits. Values the
 * chart calls accurate keep upstream's 30. */
#define CQ_WERR_MEAN 50.0

/* CHROMIQ_EXT (4.3.129): the wrong strip question has a switch of its own
 * (--wrong-strip on / off). -1: not given, then it follows -S with
 * upstream's rule, as before.
 *
 * WITH THE SWITCH ON another row must fit CLEARLY better, not just better.
 * The expected colours are an estimate, and on a real print a row read
 * correctly often fits another one a little better. Measured on 981 real
 * prints of RGB charts, each cut into strips of 6 to 30 patches (about
 * 350,000 right and 13 million wrong strips), D65 estimate converted:
 *   shuffled:    best < (1 - 0.6 / sqrt(patches)) x own
 *                10 patches 0.04 % false (0.85 % before), 0.45 % missed;
 *                from 14 patches at most 0.005 % false, 0.07 % missed
 *   fixed order: best < 0.7 x own, and own >= 50 unless the chart says its
 *                expected values are accurate; at most 0.6 % false (17 to
 *                30 % before), 11 to 39 % missed: neighbouring rows of such
 *                a chart can be nearly the same colours. */
#define CQ_WS_ROOM 0.6
#define CQ_WS_FIXED 0.7
#define CQ_WS_FIXED_MIN 50.0
static int cq_wrong_strip = -1;

static int cq_other_strip_fits(int rand, int accurate, int n, double best, double own) {
	if (rand)
		return best < (1.0 - CQ_WS_ROOM / sqrt((double)(n > 0 ? n : 1))) * own;
	return best < CQ_WS_FIXED * own && (accurate || own >= CQ_WS_FIXED_MIN);
}

static int cq_elig(int row) {
	return cq_row_elig != NULL ? cq_row_elig[row] : 0;
}

static int cq_bidi_ok(int row) {
	return cq_row_bidi != NULL ? cq_row_bidi[row] : 0;
}

static void cq_cx_json(char *b, size_t n, chcol *c);	/* 4.3.134, below cq_cx_of */

/* Emit the full per-patch payload for an accepted strip. Everything here
 * is data chartread already computed — it was simply discarded before. */
/* *event*: "strip_read", or "dual_pass_one" with *extra* fields (2026-12-31: a copy of
 * the chart's patches, which has no other conditions). */
static void cq_emit_strip(const char *event, const char *extra, chcol **scb, int stipa,
	const char *label, int bdir, double bcorr, double xbcorr, double werror,
	int verifiable, int misaligned) {
	int i;

	if (!cq_json)
		return;

	cq_out_lock();		/* #202: one whole line, see cq_emit_raw */
	fprintf(stdout,
	        "\n{\"event\":\"%s\",\"strip\":\"%s\",\"reversed\":%s,"
	        "\"corr\":%.3f,\"expected_corr\":%.3f,\"worst_de\":%.3f,"
	        "\"verifiable\":%s,\"misaligned\":%d%s,\"patches\":[",
	        event, label, bdir ? "true" : "false", bcorr, xbcorr, werror,
	        verifiable ? "true" : "false", misaligned, extra != NULL ? extra : "");
	for (i = 0; i < stipa; i++) {
		double lab_m[3], lab_e[3], xyz[3];
		double de;
		char cond[160];
		int j;
		cond[0] = '\0';
		if (extra == NULL)
			cq_cx_json(cond, sizeof(cond), scb[i]);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->XYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_m, xyz);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->eXYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_e, xyz);
		de = icmLabDE(lab_m, lab_e);
		fprintf(stdout,
		        "%s{\"id\":\"%s\",\"loc\":\"%s\",\"xyz\":[%.4f,%.4f,%.4f],"
		        "\"exyz\":[%.4f,%.4f,%.4f],\"de\":%.2f%s}",
		        i > 0 ? "," : "", scb[i]->id, scb[i]->loc,
		        scb[i]->XYZ[0], scb[i]->XYZ[1], scb[i]->XYZ[2],
		        scb[i]->eXYZ[0], scb[i]->eXYZ[1], scb[i]->eXYZ[2], de, cond);
	}
	fprintf(stdout, "]}\n");
	fflush(stdout);
	cq_out_unlock();
}

static void cq_emit_strip_read(chcol **scb, int stipa, const char *label,
	int bdir, double bcorr, double xbcorr, double werror, int verifiable,
	int misaligned) {
	cq_emit_strip("strip_read", NULL, scb, stipa, label, bdir, bcorr, xbcorr, werror,
	              verifiable, misaligned);
}

/* CHROMIQ_EXT (Knut #182 6102031563): the row index of strip *label*, or -1. */
static int cq_strip_row(alphix *paix, int totpa, const char *label) {
	int r;
	if (label == NULL || label[0] == '\0')
		return -1;
	for (r = 0; r < totpa; r++) {
		char *cand = paix->aix(paix, r);
		if (cand != NULL) {
			int same = strcmp(cand, label) == 0;
			free(cand);
			if (same)
				return r;
		}
	}
	return -1;
}

static int cq_spot_session = 0;		/* --spot-session (item 43, chromiq_spotsession.c) */
static int cq_spot_conditions = 0;	/* --spot-conditions (item 43) */

#ifdef CQ_FAKE_USB_TEST
/* tests only (tests/spot_session_wire_test.c): the instrument the fake USB
 * layer's test builds; never in a shipped build */
inst *cq_test_new_inst(a1log *log, inst_code (*uicallback)(void *cntx, inst_ui_purp purp),
                       void *cntx);
#endif

/* the i1Pro 3 driver's entries (native/instlib/i1pro3_imp.c) */
int i1pro3_cq_cond_options(void *pp, int on);
void i1pro3_cq_cond_arm(void *pp, int on);
int i1pro3_cq_cond_take(void *pp, int cond, ipatch *out, int n);

/* CHROMIQ_EXT: "X-Rite i1Pro 3: keep M0, M1 and M2 from every scan"
 * (Preferences > Beta, 2026-11-15). Asked for with --condition-dir <dir>
 * (Run.condition_dir), and then
 * used only for a real i1Pro 3, as the driver itself identifies it, reading
 * reflective strips or patches in JSON mode; in a replay only when
 * CHROMIQ_REPLAY_INSTRUMENT is i1pro3 and the script carries COND blocks.
 *
 * The driver works out all three conditions from the ONE pass it reads
 * (i1pro3_cq_cond_*, native/instlib/i1pro3_imp.c; nothing new is sent). The
 * main file <stem>.ti3 is written exactly as without this. Beside every
 * patch of the chart the other two results are kept HERE, in cq_cx, and they
 * travel with the patch at every place a reading is filed, moved, turned,
 * kept for "I read strip B" or put back (the same places that copy XYZ and
 * sp). They are written in the same autosave as the main file, each to its
 * own file NAMED BY the main file's data block hash (cq_cond_hash:
 * <dir>/<hash>-M1.ti3), with MEASUREMENT_CONDITION and CHROMIQ_CONDITION_OF.
 * So whatever brings the main file's bytes back (a Discard, a read put back,
 * a restore from old/) brings its pair back, and a changed main file has
 * none. Written before the main file is renamed into place.
 *
 * Anything that would put them out of step (a reading filed without its
 * extra results, a resume onto siblings that are missing or belong to other
 * readings, a write that fails) ends them for the session with ONE
 * {"event":"conditions","active":false,"why":...}; from then on no sibling is
 * written, and the ones on disk stop matching at the next main write. */
#define CQ_CX_MAXB 128
typedef struct {
	char v;						/* holds a reading */
	double XYZ[3];
	int spec_n;
	double wl_short, wl_long, norm;
	double spec[CQ_CX_MAXB];
} cq_cx_val;
typedef cq_cx_val cq_cx3[3];	/* [M0, M1, M2]; the main file's slot unused */

static const char *cq_cond_dir = NULL;	/* --condition-dir */
static int cq_cond_req = 0;		/* --condition-dir given */
static int cq_cond_active = 0;	/* in use for this session */
static int cq_cond_main = -1;	/* the slot the main file holds */
static int cq_cond_replay = 0;
static inst *cq_cond_it = NULL;
static chcol *cq_cx_base = NULL;
static int cq_cx_npat = 0;
static cq_cx3 *cq_cx = NULL;		/* [npat] */
static cq_cx3 *cq_vx = NULL;		/* [cq_vx_cap] the reading just taken */
static int cq_vx_cap = 0, cq_vx_n = 0, cq_vx_valid = 0;
static cq_cx3 *cq_prev_cx = NULL;	/* beside cq_prev ("I read strip B") */
static const char *cq_cond_name[3] = { "M0", "M1", "M2" };

/* CHROMIQ_EXT: the X-Rite i1Pro 2 dual scan (step 1, 2026-11-18). With
 * --dual-scale <s> (and --condition-dir) an i1Pro 2 whose readings come with
 * a UV-LED pass keeps M1 and M2 in the SAME conditions record and files as
 * the i1Pro 3 above, worked out here from the lamp and UV readings by
 * chromiq_dualscan.c (the C twin of workflow/dual_scan/model.py). Step 1
 * has no instrument part: only the replay instrument hands over dual
 * readings (CHROMIQ_REPLAY_INSTRUMENT=i1pro2, LAMP / UV lines, DUALCAL);
 * a real i1Pro 2 is refused with why "dual_not_available", and nothing at
 * all changes without --dual-scale. Every file of such a measurement says
 * so: CHROMIQ_DUAL_SCAN, CHROMIQ_DUAL_SCALE, CHROMIQ_DUAL_SCALE_SOURCE,
 * CHROMIQ_DUAL_WHITE (workflow/dual_scan/storage.py). */
static int cq_dual_req = 0;			/* --dual-scale given */
static double cq_dual_scale = 0.0; static int cq_dd_this_strip = 0;	/* the factor; the strip being read is a dual strip */
static int cq_dd_held_command(void);	/* 4.3.49: a command held while the UV pass is due (below cq_uicallback) */
/* 4.3.72 (helper 2026-11-29a, a tester's i1Pro 2, two lost connections): while
 * the second pass of a dual strip is due the instrument's ruler stream is open,
 * and only the press (the recorded UV trigger with "ruler end", 0x0209) closes
 * it. A Stop, an End measurement or any other key that would leave that wait
 * is therefore KEPT until the press, and acted on right after it
 * (cq_dd_end_take, cq_dd_strip). cq_dd_end_by bounds the wait: when no press
 * came by then, cq_uicallback leaves the wait with the kept key (the stream
 * stays open: the app asks for a replug). Nothing new is sent either way. */
static int cq_dd_end_take(void);	/* below cq_dd_held_command */
static void cq_dd_end_give_back(int ch);
/* 4.3.130, the opt-in red at once after a refused first pass: below, by the lights */
static void cq_red_note_press(void);
static void cq_red_send(void);
static void cq_red_new_strip(void);
static int cq_red_wanted(int lamp_ok);
static int cq_red_over(inst *it, const char *strip, int ended, inst_code rv, int left_open);
static int cq_red_state = 0;	/* 4.3.130, this strip's opt-in red: 1 sent, -1 the write failed, 0 neither */
static int cq_dd_end_press_ms(void);
static int cq_dd_end_key = 0;		/* the kept key, 0 = none */
static double cq_dd_end_by = 0.0;	/* cq_now_ms() the kept key leaves the wait anyway; 0 = off */
#define CQ_DD_END_PRESS_MS 60000	/* how long the press is waited for after a Stop */
/* 4.3.72 (safety review, open point 6): that bound ran out, so the ruler
 * stream is still open. The session then ENDS at once, the way Save and stop
 * ends it (readings written, "aborted", the instrument closed): no prompt,
 * no keep measuring, no hold, so no lamp pass can follow over the open
 * stream (the wedge a tester's i1Pro 2 showed). */
static int cq_dd_must_end = 0;
static const char *cq_dual_source = "standard";	/* --dual-scale-source */
static const char *cq_dual_white = "instrument";	/* --dual-white */
static const char *cq_dual_chosen = "M0";	/* --dual-chosen: the Measure tab's choice */
static int cq_cond_dual = 0;			/* the record comes from dual readings */
static int cq_resuming = 0;			/* -r: this session continues the main file */
/* 4.3.49 (Basti, 2026-11-19: "if the tab tells and guides users to remeasure
 * certain strips then it would be an annoyance if this then makes them loose
 * the other condition files"). THE RECORD IS KEPT. When the other conditions
 * end for the rest of a sitting (a reading that brings none: a dual strip
 * without its UV pass, an i1Pro 3 reading without its conditions, a typed
 * patch, ...), the patches already read keep theirs and every patch filed
 * from then on is M0 only: its M1 / M2 are CLEARED, never left from an
 * earlier reading. While every read patch has them the files are the
 * complete pair as before (conditions/<hash>-Mx.ti3, byte for byte); while
 * some have M0 only they are written under another name,
 * conditions/<hash>-Mx.partial.ti3, holding only the patches that have them,
 * which no reader before 4.3.49 looks for or deletes (Build Profile never
 * offers it). A Continue takes either back (cq_cond_resume) and reads with
 * the conditions again. Nothing here changes what is sent to an
 * instrument: every decision that arms one asks cq_cond_live(), which is
 * false exactly where cq_cond_active was false before (after an end). Only
 * "memory" and "write" still end the record itself. */
static int cq_cond_keep = 0;		/* the record outlives an end of the conditions */
static int cq_cond_keep_empty = 0;	/* a dual measurement: a Continue without any pair takes its read patches as M0 only */
static int cq_cond_m0only = 0;		/* from now on a reading brings no other conditions */
static int cq_cond_live(void) { return cq_cond_active && !cq_cond_m0only; }

static int cq_dual_word_ok(const char *w) {
	int i;
	if (w == NULL || w[0] == '\0' || strlen(w) > 24)
		return 0;
	for (i = 0; w[i] != '\0'; i++)
		if (!((w[i] >= 'a' && w[i] <= 'z') || (w[i] >= '0' && w[i] <= '9') || w[i] == '_'))
			return 0;
	return 1;
}

static cq_cx3 *cq_cx_of(chcol *c) {
	long i;
	if (!cq_cond_active || cq_cx == NULL || c == NULL)
		return NULL;
	i = (long)(c - cq_cx_base);
	return (i >= 0 && i < cq_cx_npat) ? &cq_cx[i] : NULL;
}

/* 4.3.134: the other conditions of a patch just filed, for the app's live
 * colour check of a sheet whose profile was built from M1 or M2:
 * ,"cond":{"M1":[X,Y,Z],"M2":[X,Y,Z]}. "" without them, so every event of a
 * session without conditions is what it was. */
static void cq_cx_json(char *b, size_t n, chcol *c) {
	static const char *nm[3] = { "M0", "M1", "M2" };
	cq_cx3 *a = cq_cx_of(c);
	size_t at = 0;
	int k, any = 0;
	b[0] = '\0';
	for (k = 0; a != NULL && k < 3; k++) {
		if (k == cq_cond_main || !(*a)[k].v)
			continue;
		at += (size_t)snprintf(b + at, n - at, "%s\"%s\":[%.4f,%.4f,%.4f]",
		                       any ? "," : ",\"cond\":{", nm[k],
		                       (*a)[k].XYZ[0], (*a)[k].XYZ[1], (*a)[k].XYZ[2]);
		any = 1;
		if (at + 2 >= n) {
			b[0] = '\0';
			return;
		}
	}
	if (any)
		snprintf(b + at, n - at, "}");
}

static void cq_cond_lose(const char *why) {
	if (!cq_cond_active)
		return;
	if (cq_cond_keep && strcmp(why, "memory") != 0 && strcmp(why, "write") != 0) {
		/* 4.3.49: the record is kept; the device side exactly as at an end */
		if (cq_cond_m0only)
			return;
		cq_cond_m0only = 1;
		if (cq_cond_it != NULL && !cq_cond_replay && cq_cond_it->dtype == instI1Pro3)
			i1pro3_cq_cond_arm(cq_cond_it, 0);
		cq_emit_raw("{\"event\":\"conditions\",\"active\":false,\"why\":\"%s\",\"kept\":true}", why);
		return;
	}
	cq_cond_active = 0;
	cq_cond_keep = 0;
	cq_cond_m0only = 0;
	if (cq_cond_it != NULL && !cq_cond_replay && cq_cond_it->dtype == instI1Pro3)
		i1pro3_cq_cond_arm(cq_cond_it, 0);
	cq_emit_raw("{\"event\":\"conditions\",\"active\":false,\"why\":\"%s\"}", why);
}

/* Patch values: copy, clear, swap (beside the same operation on XYZ / sp). */
static void cq_cx_copy(chcol *d, chcol *s) {
	cq_cx3 *a = cq_cx_of(d), *b = cq_cx_of(s);
	if (a != NULL && b != NULL)
		memcpy(*a, *b, sizeof(cq_cx3));
}
static void cq_cx_clear(chcol *d) {
	cq_cx3 *a = cq_cx_of(d);
	if (a != NULL)
		memset(*a, 0, sizeof(cq_cx3));
}
static void cq_cx_swap(chcol *x, chcol *y) {
	cq_cx3 *a = cq_cx_of(x), *b = cq_cx_of(y), t;
	if (a == NULL || b == NULL)
		return;
	memcpy(t, *a, sizeof(cq_cx3));
	memcpy(*a, *b, sizeof(cq_cx3));
	memcpy(*b, t, sizeof(cq_cx3));
}
static void cq_cx_save(cq_cx3 *dst, chcol *s) {
	cq_cx3 *a = cq_cx_of(s);
	if (dst != NULL && a != NULL)
		memcpy(*dst, *a, sizeof(cq_cx3));
}
static void cq_cx_load(chcol *d, cq_cx3 *src) {
	cq_cx3 *a = cq_cx_of(d);
	if (src != NULL && a != NULL)
		memcpy(*a, *src, sizeof(cq_cx3));
}

static int cq_cx_from_ipatch(cq_cx_val *d, ipatch *v) {
	int j;
	memset(d, 0, sizeof(*d));
	if (v->XYZ_v == 0 || v->sp.spec_n > CQ_CX_MAXB)
		return 0;
	for (j = 0; j < 3; j++)
		d->XYZ[j] = v->XYZ[j];
	d->spec_n = v->sp.spec_n;
	d->wl_short = v->sp.spec_wl_short;
	d->wl_long = v->sp.spec_wl_long;
	d->norm = v->sp.norm;
	for (j = 0; j < v->sp.spec_n; j++)
		d->spec[j] = v->sp.spec[j];
	d->v = 1;
	return 1;
}

/* CHROMIQ_EXT: the i1Pro 2 dual scan's device side (step 2). */
static int cq_dual_table = 0;	/* --dual-table: patch by patch on the i1iO 2 table */
static int cq_dd_nocal = 0;		/* -N was given */
#include "cq_ruler.h"
#include "cq_dual.h"
/* 4.3.52: the blue before the return pass of a dual scan (the lights Beta,
 * cq_lights_second_pass_* below; nothing unless both options are on) */
static void cq_lights_second_pass_due(int lamp_ok);
static void cq_lights_second_pass_over(void);
static void cq_lights_second_pass_poll(void);
static void cq_dd_rlog_flush(void);	/* 4.3.134: the last dual strip's ruler record into the log */
static const char *cq_ruler_end_name(int e);	/* 4.3.148: the same words as ruler_strip */
static const char *cq_ruler_giveup_name(int g);
static void cq_strip_light_flush(void);	/* 4.3.148: the last refused strip's light */
#include "chromiq_dualcal.h"
#include "chromiq_dualdev.c"

/* The driver's record of the reading read_strip / read_sample just made
 * (n values), or nothing when it did not end with a reading. */
static void cq_cond_after_read(int rv, int n) {
	ipatch *tmp;
	int c, i, ok = 1;
	if (!cq_cond_active)
		return;
	cq_vx_valid = 0;
	cq_vx_n = 0;
	cq_dd.keep_m0 = 0;	/* 2026-12-28: for one strip only */
	if (cq_cond_m0only)
		return;			/* 4.3.49: after an end, nothing is taken from a reading */
	if ((rv != inst_ok && (rv & inst_mask) != inst_user_trig) || n <= 0)
		return;
	if (n > cq_vx_cap) {
		free(cq_vx);
		if ((cq_vx = (cq_cx3 *)calloc((size_t)n, sizeof(cq_cx3))) == NULL) {
			cq_vx_cap = 0;
			cq_cond_lose("memory");
			return;
		}
		cq_vx_cap = n;
	}
	if ((tmp = (ipatch *)calloc((size_t)n, sizeof(ipatch))) == NULL) {
		cq_cond_lose("memory");
		return;
	}
	memset(cq_vx, 0, sizeof(cq_cx3) * (size_t)n);
	if (cq_cond_dual && !cq_cond_replay) {	/* the i1Pro 2 dual scan, a real instrument (step 2) */
		free(tmp);
		if (cq_dd.why != NULL || cq_dd.n != n || cq_dd.vx == NULL) {
			static char buf[64];
			snprintf(buf, sizeof(buf), "dual_%s", cq_dd.why != NULL ? cq_dd.why : "record");
			cq_dd.on = 0;
			i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
			cq_cond_lose(buf);
			return;
		}
		for (i = 0; i < n; i++) {
			memcpy(&cq_vx[i][1], &cq_dd.vx[i][1], sizeof(cq_cx_val));
			memcpy(&cq_vx[i][2], &cq_dd.vx[i][2], sizeof(cq_cx_val));
		}
		cq_vx_n = n;
		cq_vx_valid = 1;
		return;
	}
	if (cq_cond_dual) {			/* the i1Pro 2 dual scan (step 1) */
		const cq_dual_cal *cal = NULL;
		const double *lamp = NULL, *uv = NULL;
		const char *why = NULL;
		double m1[CQ_DUAL_NB], m2[CQ_DUAL_NB];
		if (!cq_replay_dual_take(n, &cal, &lamp, &uv))
			why = "record";
		else if (cal == NULL)
			why = "dual_no_dual_calibration";
		else if (uv == NULL)
			why = "dual_uv_pass_missing";
		for (i = 0; why == NULL && i < n; i++) {
			const char *r = cq_dual_patch(cal, cq_dual_scale, lamp + i * CQ_DUAL_NB,
			                              uv + i * CQ_DUAL_NB, m1, m2);
			if (r != NULL) {
				static char buf[64];
				snprintf(buf, sizeof(buf), "dual_%s", r);
				why = buf;
				break;
			}
			cq_replay_spec_to_patch(lamp + i * CQ_DUAL_NB, CQ_DUAL_NB, &tmp[0]);
			cq_cx_from_ipatch(&cq_vx[i][0], &tmp[0]);
			cq_replay_spec_to_patch(m1, CQ_DUAL_NB, &tmp[0]);
			cq_cx_from_ipatch(&cq_vx[i][1], &tmp[0]);
			cq_replay_spec_to_patch(m2, CQ_DUAL_NB, &tmp[0]);
			cq_cx_from_ipatch(&cq_vx[i][2], &tmp[0]);
		}
		free(tmp);
		if (why != NULL) {
			cq_cond_lose(why);
			return;
		}
		cq_vx_n = n;
		cq_vx_valid = 1;
		return;
	}
	for (c = 0; c < 3 && ok; c++) {
		if (c == cq_cond_main)
			continue;
		ok = cq_cond_replay ? cq_replay_cond_take(c, tmp, n)
		                    : i1pro3_cq_cond_take(cq_cond_it, c, tmp, n);
		for (i = 0; ok && i < n; i++)
			ok = cq_cx_from_ipatch(&cq_vx[i][c], &tmp[i]);
	}
	free(tmp);
	if (ok) {
		cq_vx_n = n;
		cq_vx_valid = 1;
	}
}

/* A reading is filed: patch *d* gets reading *ix* of the last read. */
static void cq_cond_file(chcol *d, int ix) {
	cq_cx3 *a;
	int c;
	if (!cq_cond_active)
		return;
	a = cq_cx_of(d);
	if (cq_cond_m0only || !cq_vx_valid || ix < 0 || ix >= cq_vx_n || a == NULL) {
		if (!cq_cond_m0only && !cq_dd.keep_m0)
			cq_cond_lose("record");
		/* 4.3.49: a patch filed without its conditions is M0 only: the
		 * ones of its earlier reading never stay beside the new M0 */
		if (cq_cond_active && a != NULL)
			for (c = 0; c < 3; c++)
				if (c != cq_cond_main)
					memset(&(*a)[c], 0, sizeof(cq_cx_val));
		return;
	}
	for (c = 0; c < 3; c++)
		if (c != cq_cond_main)
			(*a)[c] = cq_vx[ix][c];
}

/* Around one read_strip / read_sample. */
static void cq_cond_arm(int on) {
	if (!cq_cond_live() || cq_cond_replay || cq_cond_dual || cq_cond_it == NULL)
		return;
	i1pro3_cq_cond_arm(cq_cond_it, on);
}

/* CRC-32 (IEEE, as zlib) over the data block, '\r' left out: the same as
 * workflow/i1pro3_conditions.py::data_block_hash. Returns 0 on success. */
static unsigned long cq_crc_tab[256];
static void cq_crc_init(void) {
	unsigned long c;
	int n, k;
	if (cq_crc_tab[1] != 0)
		return;
	for (n = 0; n < 256; n++) {
		c = (unsigned long)n;
		for (k = 0; k < 8; k++)
			c = (c & 1) ? 0xedb88320UL ^ (c >> 1) : c >> 1;
		cq_crc_tab[n] = c;
	}
}

static int cq_line_is(const char *b, long n, const char *word) {
	/* the line b[0..n) is *word*, with blanks around it allowed */
	long i = 0, j = n, w = (long)strlen(word);
	while (i < j && (b[i] == ' ' || b[i] == '\t')) i++;
	while (j > i && (b[j - 1] == ' ' || b[j - 1] == '\t' || b[j - 1] == '\r')) j--;
	return (j - i) == w && strncmp(b + i, word, (size_t)w) == 0;
}

static char *cq_read_all(const char *path, long *len) {
	FILE *fp;
	char *buf;
	long n;
	if ((fp = fopen(path, "rb")) == NULL)
		return NULL;
	fseek(fp, 0, SEEK_END);
	n = ftell(fp);
	fseek(fp, 0, SEEK_SET);
	if (n < 0 || (buf = (char *)malloc((size_t)n + 1)) == NULL) {
		fclose(fp);
		return NULL;
	}
	if (fread(buf, 1, (size_t)n, fp) != (size_t)n) {
		fclose(fp);
		free(buf);
		return NULL;
	}
	fclose(fp);
	buf[n] = '\0';
	*len = n;
	return buf;
}

static int cq_cond_hash(const char *path, char *out, size_t outlen) {
	char *buf;
	long len, p, ls, start = -1, end = -1, nbytes = 0;
	unsigned long crc = 0xffffffffUL;
	if ((buf = cq_read_all(path, &len)) == NULL)
		return 1;
	for (p = 0; p < len; ) {			/* find the lines */
		ls = p;
		while (p < len && buf[p] != '\n') p++;
		if (start < 0 && cq_line_is(buf + ls, p - ls, "BEGIN_DATA"))
			start = p + 1;
		else if (start >= 0 && cq_line_is(buf + ls, p - ls, "END_DATA")) {
			end = ls;
			break;
		}
		p++;
	}
	if (start < 0 || end < start) {
		free(buf);
		return 1;
	}
	cq_crc_init();
	for (p = start; p < end; p++) {
		unsigned char ch = (unsigned char)buf[p];
		if (ch == '\r')
			continue;
		crc = cq_crc_tab[(crc ^ ch) & 0xff] ^ (crc >> 8);
		nbytes++;
	}
	free(buf);
	snprintf(out, outlen, "%ld-%08lx", nbytes, (crc ^ 0xffffffffUL) & 0xffffffffUL);
	return 0;
}

static int cq_rename_over(const char *tmp, const char *real) {
#ifdef NT
	int tries;
	for (tries = 0; tries < 10; tries++) {
		unsigned long e;
		if (MoveFileExA(tmp, real, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
			return 0;
		e = (unsigned long)GetLastError();
		if (e != ERROR_SHARING_VIOLATION && e != ERROR_LOCK_VIOLATION
		 && e != ERROR_ACCESS_DENIED)
			break;
		Sleep(100);
	}
	return 1;
#else
	return rename(tmp, real) != 0;
#endif
}

/* The file of condition c for the main data block *hash* (Run.condition_ti3:
 * <condition dir>/<hash>-<Mx>.ti3). */
static void cq_cond_path(char *out, size_t n, const char *hash, int c) {
	snprintf(out, n, "%s/%s-%s.ti3", cq_cond_dir, hash, cq_cond_name[c]);
}
/* 4.3.49: the same, for a record in which some patches have M0 only */
static void cq_cond_path_partial(char *out, size_t n, const char *hash, int c) {
	snprintf(out, n, "%s/%s-%s.partial.ti3", cq_cond_dir, hash, cq_cond_name[c]);
}
/* Patch i has every condition besides the main one. */
static int cq_cx_has_all(int i) {
	int c;
	for (c = 0; c < 3; c++)
		if (c != cq_cond_main && !cq_cx[i][c].v)
			return 0;
	return 1;
}

/* Split one CGATS data line into tokens (a quoted token stays whole).
 * Returns the count; tok[] point into buf, which is modified. */
static int cq_tokens(char *buf, char **tok, int max) {
	int n = 0;
	char *p = buf;
	while (*p != '\0' && n < max) {
		while (*p == ' ' || *p == '\t') p++;
		if (*p == '\0')
			break;
		tok[n++] = p;
		if (*p == '"') {
			p++;
			while (*p != '\0' && *p != '"') p++;
			if (*p == '"') p++;
		} else
			while (*p != '\0' && *p != ' ' && *p != '\t') p++;
		if (*p != '\0')
			*p++ = '\0';
	}
	return n;
}

#define CQ_MAXF 256
/* Write condition c's file from the main file's text: the header copied with
 * the condition declared (and an INSTRUMENT_FILTER the main carried taken
 * off; an M2 file says UVCUT, as a -F u file does), every data row of the
 * first table with its colour values replaced by the condition's, by
 * SAMPLE_LOC, and anything after the first table copied as it is. Never
 * calls error(); returns 0 on success. */
static int cq_cond_write_one(const char *text, long len, int c, const char *hash,
                             const char *path, int partial) {
	/* partial < 0: every row (the complete pair, as before 4.3.49); else
	 * only the rows whose patch has all its conditions, which must be
	 * exactly *partial* rows (NUMBER_OF_SETS says so) */
	int written = 0;
	FILE *fp;
	long p = 0, ls, le;
	int first = 1, state = 0;	/* 0 header, 1 format, 2 data, 3 rest */
	int nf = 0, lix = -1, xix[3] = { -1, -1, -1 }, lab[3] = { -1, -1, -1 };
	int spix[CQ_MAXF], nsp = 0, k, row = 0, ok = 1;
	char *fields[CQ_MAXF], fbuf[8192], lbuf[16384];
	int fblen = 0;
	if ((fp = fopen(path, "wb")) == NULL)
		return 1;
	for (k = 0; k < CQ_MAXF; k++)
		spix[k] = -1;
	while (p < len && ok) {
		long n;
		ls = p;
		while (p < len && text[p] != '\n') p++;
		le = p;
		if (le > ls && text[le - 1] == '\r') le--;
		n = le - ls;
		p++;
		if (n >= (long)sizeof(lbuf)) { ok = 0; break; }
		memcpy(lbuf, text + ls, (size_t)n);
		lbuf[n] = '\0';
		if (state == 0) {
			if (strncmp(lbuf, "INSTRUMENT_FILTER", 17) == 0
			 || strcmp(lbuf, "KEYWORD \"INSTRUMENT_FILTER\"") == 0
			 || strncmp(lbuf, "KEYWORD \"MEASUREMENT_CONDITION", 30) == 0
			 || strncmp(lbuf, "MEASUREMENT_CONDITION", 21) == 0
			 || strncmp(lbuf, "KEYWORD \"CHROMIQ_CONDITION_OF\"", 30) == 0
			 || strncmp(lbuf, "CHROMIQ_CONDITION_OF", 20) == 0)
				continue;
			fprintf(fp, "%s\n", lbuf);
			if (first) {
				first = 0;
				fprintf(fp, "KEYWORD \"MEASUREMENT_CONDITION\"\nMEASUREMENT_CONDITION \"%s\"\n"
				            "KEYWORD \"CHROMIQ_CONDITION_OF\"\nCHROMIQ_CONDITION_OF \"%s\"\n",
				        cq_cond_name[c], hash);
				if (c == 2)
					fprintf(fp, "KEYWORD \"INSTRUMENT_FILTER\"\nINSTRUMENT_FILTER \"UVCUT\"\n");
				/* the i1Pro 2 dual scan: the main file carries these from
				 * the session's start (cq_cond_for_session); copied as they
				 * are below, nothing to add here */
			}
			if (cq_line_is(lbuf, n, "BEGIN_DATA_FORMAT"))
				state = 1;
			continue;
		}
		if (state == 1) {
			fprintf(fp, "%s\n", lbuf);
			if (cq_line_is(lbuf, n, "END_DATA_FORMAT")) {
				for (k = 0; k < nf; k++) {
					const char *f = fields[k];
					if (strcmp(f, "SAMPLE_LOC") == 0) lix = k;
					else if (strcmp(f, "XYZ_X") == 0) xix[0] = k;
					else if (strcmp(f, "XYZ_Y") == 0) xix[1] = k;
					else if (strcmp(f, "XYZ_Z") == 0) xix[2] = k;
					else if (strcmp(f, "LAB_L") == 0) lab[0] = k;
					else if (strcmp(f, "LAB_A") == 0) lab[1] = k;
					else if (strcmp(f, "LAB_B") == 0) lab[2] = k;
					else if (strncmp(f, "SPEC_", 5) == 0 && nsp < CQ_MAXF)
						spix[k] = nsp++;
				}
				if (lix < 0)
					ok = 0;
				state = 2;
				continue;
			}
			if (fblen + n + 1 < (long)sizeof(fbuf)) {
				char *dst = fbuf + fblen;
				memcpy(dst, lbuf, (size_t)n + 1);
				fblen += (int)n + 1;
				nf += cq_tokens(dst, fields + nf, CQ_MAXF - nf);
			} else
				ok = 0;
			continue;
		}
		if (state == 2) {
			char *tok[CQ_MAXF], loc[64];
			int nt, i, pi = -1;
			cq_cx_val *x;
			if (cq_line_is(lbuf, n, "BEGIN_DATA")) {
				fprintf(fp, "%s\n", lbuf);
				continue;
			}
			if (cq_line_is(lbuf, n, "END_DATA")) {
				fprintf(fp, "%s\n", lbuf);
				state = 3;
				continue;
			}
			if (partial >= 0 && strncmp(lbuf, "NUMBER_OF_SETS", 14) == 0) {
				fprintf(fp, "NUMBER_OF_SETS %d\n", partial);
				continue;
			}
			if (n == 0 || strncmp(lbuf, "NUMBER_OF_SETS", 14) == 0) {
				fprintf(fp, "%s\n", lbuf);
				continue;
			}
			nt = cq_tokens(lbuf, tok, CQ_MAXF);
			if (nt != nf) { ok = 0; break; }
			snprintf(loc, sizeof(loc), "%s", tok[lix][0] == '"' ? tok[lix] + 1 : tok[lix]);
			if (strlen(loc) > 0 && loc[strlen(loc) - 1] == '"')
				loc[strlen(loc) - 1] = '\0';
			/* save_ti3 writes the read patches in patch order: try that first */
			for (i = row; i < cq_cx_npat; i++)
				if (cq_cx_base[i].rr && strcmp(cq_cx_base[i].loc, loc) == 0) { pi = i; break; }
			if (pi < 0)
				for (i = 0; i < cq_cx_npat; i++)
					if (strcmp(cq_cx_base[i].loc, loc) == 0) { pi = i; break; }
			if (pi >= 0 && partial >= 0 && !cq_cx_has_all(pi)) {
				row = pi + 1;
				continue;		/* M0 only: not in a partial file */
			}
			if (pi < 0 || !(x = &cq_cx[pi][c])->v) { ok = 0; break; }
			row = pi + 1;
			written++;
			{
				char nums[CQ_MAXF][32];
				double labv[3], xyz1[3];
				for (k = 0; k < 3; k++)
					xyz1[k] = x->XYZ[k] / 100.0;
				icmXYZ2Lab(&icmD50, labv, xyz1);
				for (k = 0; k < nt; k++) {
					int j;
					nums[k][0] = '\0';
					for (j = 0; j < 3; j++) {
						if (k == xix[j]) snprintf(nums[k], 32, "%.6f", x->XYZ[j]);
						if (k == lab[j]) snprintf(nums[k], 32, "%.6f", labv[j]);
					}
					if (spix[k] >= 0) {
						if (spix[k] >= x->spec_n) { ok = 0; break; }
						snprintf(nums[k], 32, "%.6f", x->spec[spix[k]]);
					}
				}
				if (!ok)
					break;
				if (nsp > 0 && nsp != x->spec_n) { ok = 0; break; }
				for (k = 0; k < nt; k++)
					fprintf(fp, "%s%s", k ? " " : "", nums[k][0] ? nums[k] : tok[k]);
				fprintf(fp, " \n");
			}
			continue;
		}
		fprintf(fp, "%s\n", lbuf);		/* the rest: another table */
	}
	if (fclose(fp) != 0)
		ok = 0;
	if (state < 3)
		ok = 0;
	if (partial >= 0 && written != partial)
		ok = 0;
	return ok ? 0 : 1;
}

/* Every read patch has its extra results (else a file would be short). */
static int cq_cond_complete(chcol *cols, int npat) {
	int i, c;
	for (i = 0; i < npat; i++) {
		if (!cols[i].rr)
			continue;
		for (c = 0; c < 3; c++)
			if (c != cq_cond_main && !cq_cx[i][c].v)
				return 0;
	}
	return 1;
}

static char cq_cond_last[64] = "";	/* the pair THIS session wrote last */
static char cq_cond_pending[64] = "";	/* written, its main not yet in place */

/* The two condition files for the main file *mainfile* (already on disk,
 * under its temporary or its real name). Called from the autosave before
 * the main file's rename, and after the final save. A failure removes its
 * own temporary files and ends the conditions for the session; the main
 * file is never affected.
 *
 * THE ORDER (review F4, 2026-11-15), so that a crash at any point leaves
 * no pair that is not its main's and loses as little as possible:
 *   1. each new file is written under a temporary name (.cqtmp) and renamed
 *      to its final name, which carries the NEW readings' hash, so it can
 *      never be taken for the pair of the main still on disk;
 *   2. the caller renames the main file into place;
 *   3. cq_cond_commit() then removes the pair this session wrote before
 *      (never the one that was there at Start: a Discard needs it).
 * A crash before 2 leaves the old main with its old pair intact (the new
 * files match no main and are pruned later); a crash between 2 and 3
 * leaves the new main with its new pair and an extra old pair (pruned
 * later). Renaming the pair AFTER the main instead would lose the new pair
 * in that window, and removing the old pair BEFORE the main (the earlier
 * order) lost the old main's pair. */
static void cq_cond_write(const char *mainfile) {
	char hash[64], path[MAXNAMEL + 200], tmp[MAXNAMEL + 220], *text;
	long len;
	int c;
	int partial = -1, i;
	cq_cond_pending[0] = '\0';
	if (!cq_cond_active)
		return;
	if (!cq_cond_complete(cq_cx_base, cq_cx_npat)) {
		if (!cq_cond_keep) {
			cq_cond_lose("record");
			return;
		}
		/* 4.3.49: some read patches have M0 only: the partial pair */
		for (partial = 0, i = 0; i < cq_cx_npat; i++)
			if (cq_cx_base[i].rr && cq_cx_has_all(i))
				partial++;
	}
	if (cq_cond_hash(mainfile, hash, sizeof(hash)) != 0
	 || (text = cq_read_all(mainfile, &len)) == NULL) {
		cq_cond_lose("write");
		return;
	}
	for (c = 0; c < 3 && partial != 0; c++) {	/* no patch with them: no file */
		if (c == cq_cond_main)
			continue;
		if (partial < 0)
			cq_cond_path(path, sizeof(path), hash, c);
		else
			cq_cond_path_partial(path, sizeof(path), hash, c);
		snprintf(tmp, sizeof(tmp), "%s.cqtmp", path);
		if (cq_cond_write_one(text, len, c, hash, tmp, partial) != 0
		 || cq_rename_over(tmp, path) != 0) {
			remove(tmp);
			free(text);
			cq_cond_lose("write");
			return;
		}
	}
	free(text);
	snprintf(cq_cond_pending, sizeof(cq_cond_pending), "%s", hash);
}

/* The main file written by the last cq_cond_write is now in place: the pair
 * this session wrote before it goes, last of all. */
static void cq_cond_commit(void) {
	char path[MAXNAMEL + 200];
	int c;
	if (cq_cond_pending[0] == '\0')
		return;
	if (cq_cond_last[0] != '\0' && strcmp(cq_cond_last, cq_cond_pending) != 0) {
		for (c = 0; c < 3; c++) {
			if (c == cq_cond_main)
				continue;
			cq_cond_path(path, sizeof(path), cq_cond_last, c);
			remove(path);
			cq_cond_path_partial(path, sizeof(path), cq_cond_last, c);
			remove(path);		/* 4.3.49: whichever of the two it was */
		}
	}
	snprintf(cq_cond_last, sizeof(cq_cond_last), "%s", cq_cond_pending);
	cq_cond_pending[0] = '\0';
}

/* A resumed session: the siblings come back from disk, by SAMPLE_LOC, but
 * only those written with the readings the main file holds now (its hash).
 * Returns 0 when every read patch has its extra results again. */
static int cq_cond_load_one(const char *path, int c, const char *hash,
                            chcol *cols, int npat) {
	cgats *rcg;
	int lix, ki, i, j, k, cieix[3], islab = 0, hasspec = 0, spn = 0;
	int spi[CQ_CX_MAXB];
	double wls = 0.0, wll = 0.0;
	char buf[64];
	const char *fname[2][3] = { { "XYZ_X", "XYZ_Y", "XYZ_Z" },
	                            { "LAB_L", "LAB_A", "LAB_B" } };
	rcg = new_cgats();
	rcg->add_other(rcg, "CTI3");
	if (rcg->read_name(rcg, path) || rcg->ntables < 1
	 || (ki = rcg->find_kword(rcg, 0, "CHROMIQ_CONDITION_OF")) < 0
	 || strcmp(rcg->t[0].kdata[ki], hash) != 0
	 || (lix = rcg->find_field(rcg, 0, "SAMPLE_LOC")) < 0
	 || rcg->t[0].ftype[lix] != cs_t) {
		rcg->del(rcg);
		return 1;
	}
	if (rcg->find_field(rcg, 0, "LAB_L") >= 0)
		islab = 1;
	for (j = 0; j < 3; j++)
		if ((cieix[j] = rcg->find_field(rcg, 0, fname[islab][j])) < 0
		 || rcg->t[0].ftype[cieix[j]] != r_t) {
			rcg->del(rcg);
			return 1;
		}
	if ((ki = rcg->find_kword(rcg, 0, "SPECTRAL_BANDS")) >= 0) {
		int a, b;
		spn = atoi(rcg->t[0].kdata[ki]);
		a = rcg->find_kword(rcg, 0, "SPECTRAL_START_NM");
		b = rcg->find_kword(rcg, 0, "SPECTRAL_END_NM");
		if (spn <= 1 || spn > CQ_CX_MAXB || a < 0 || b < 0) {
			rcg->del(rcg);
			return 1;
		}
		wls = atof(rcg->t[0].kdata[a]);
		wll = atof(rcg->t[0].kdata[b]);
		for (j = 0; j < spn; j++) {
			int nm = (int)(wls + ((double)j / (spn - 1.0)) * (wll - wls) + 0.5);
			sprintf(buf, "SPEC_%03d", nm);
			if ((spi[j] = rcg->find_field(rcg, 0, buf)) < 0
			 || rcg->t[0].ftype[spi[j]] != r_t) {
				rcg->del(rcg);
				return 1;
			}
		}
		hasspec = 1;
	}
	for (i = 0; i < npat; i++) {
		cq_cx_val *x = &cq_cx[i][c];
		if (!cols[i].rr)
			continue;
		for (k = 0; k < rcg->t[0].nsets; k++)
			if (strcmp(cols[i].loc, (char *)rcg->t[0].fdata[k][lix]) == 0)
				break;
		if (k >= rcg->t[0].nsets)
			continue;			/* left without: cq_cond_complete says so */
		memset(x, 0, sizeof(*x));
		for (j = 0; j < 3; j++)
			x->XYZ[j] = *((double *)rcg->t[0].fdata[k][cieix[j]]);
		if (islab) {
			icmLab2XYZ(&icmD50, x->XYZ, x->XYZ);
			for (j = 0; j < 3; j++)
				x->XYZ[j] *= 100.0;
		}
		if (hasspec) {
			x->spec_n = spn;
			x->wl_short = wls;
			x->wl_long = wll;
			x->norm = 100.0;
			for (j = 0; j < spn; j++)
				x->spec[j] = *((double *)rcg->t[0].fdata[k][spi[j]]);
		}
		x->v = 1;
	}
	rcg->del(rcg);
	return 0;
}

/* The main file on disk: 0 none / no readings yet, 1 readings without the
 * dual-scan keyword (single scans), 2 readings with it (a dual scan). */
static int cq_dual_main_kind(const char *mainfile) {
	char *buf;
	long len;
	int kind;
	if (mainfile == NULL || (buf = cq_read_all(mainfile, &len)) == NULL)
		return 0;
	if (strstr(buf, "\nBEGIN_DATA\n") == NULL && strstr(buf, "\nBEGIN_DATA\r\n") == NULL)
		kind = 0;
	else {
		char *b = strstr(buf, "\nBEGIN_DATA");
		char *e = b != NULL ? strstr(b, "\nEND_DATA") : NULL;
		long rows = 0;
		char *q;
		for (q = b != NULL ? b + 1 : NULL; q != NULL && e != NULL && q < e; q = strchr(q + 1, '\n'))
			rows++;
		kind = rows <= 1 ? 0 : (strstr(buf, "CHROMIQ_DUAL_SCAN") != NULL ? 2 : 1);
	}
	free(buf);
	return kind;
}

/* The value of header keyword *kw* in the main file's text ("" when none):
 * the line `KW "value"` (not KEYWORD "KW"). */
static void cq_dual_kw(const char *buf, const char *kw, char *out, size_t outlen) {
	const char *q = buf;
	size_t kl = strlen(kw);
	out[0] = '\0';
	while (q != NULL && (q = strstr(q, kw)) != NULL) {
		if ((q == buf || q[-1] == '\n') && q[kl] == ' ' && q[kl + 1] == '"') {
			const char *a = q + kl + 2, *e = strchr(a, '"');
			size_t n = e != NULL ? (size_t)(e - a) : 0;
			if (n >= outlen)
				n = outlen - 1;
			memcpy(out, a, n);
			out[n] = '\0';
			return;
		}
		q += kl;
	}
}

/* REVIEW 2026-11-18 (M1, S1): a dual measurement is continued only as a
 * dual scan with the factor, its source and the white reference it was
 * started with. Asked once per session before anything is read, for a
 * resumed main file that holds dual readings; NULL = may go on, else the
 * error kind (workflow/dual_scan/reasons.py): "mixed_scan_kind" (continued
 * as a single scan) or "mixed_factor". The main file is not touched. */
static const char *cq_dual_resume_refusal(void) {
	char *buf;
	long len;
	const char *why = NULL;
	if (!cq_resuming || cq_sctx.outname == NULL
	 || cq_dual_main_kind(cq_sctx.outname) != 2)
		return NULL;
	if (!cq_dual_req)
		return "mixed_scan_kind";
	if ((buf = cq_read_all(cq_sctx.outname, &len)) == NULL)
		return "mixed_factor";
	{
		char sv[40], src[40], wh[40], now[40];
		cq_dual_kw(buf, "CHROMIQ_DUAL_SCALE", sv, sizeof(sv));
		cq_dual_kw(buf, "CHROMIQ_DUAL_SCALE_SOURCE", src, sizeof(src));
		cq_dual_kw(buf, "CHROMIQ_DUAL_WHITE", wh, sizeof(wh));
		snprintf(now, sizeof(now), "%.4f", cq_dual_scale);
		if (strcmp(sv, now) != 0 || strcmp(src, cq_dual_source) != 0
		 || strcmp(wh, cq_dual_white) != 0)
			why = "mixed_factor";
	}
	free(buf);
	return why;
}

static int cq_cond_resume_partial = 0;	/* 4.3.49: the record taken back has patches with M0 only */
static int cq_cond_resume(const char *mainfile, chcol *cols, int npat) {
	char hash[64], path[MAXNAMEL + 200];
	int c, any = 0, i, ok = 1;
	cq_cond_resume_partial = 0;
	for (i = 0; i < npat; i++)
		if (cols[i].rr)
			any = 1;
	if (!any)
		return 0;				/* nothing read yet: a clean start */
	if (cq_cond_hash(mainfile, hash, sizeof(hash)) != 0)
		return 1;
	for (c = 0; c < 3 && ok; c++) {
		if (c == cq_cond_main)
			continue;
		cq_cond_path(path, sizeof(path), hash, c);
		if (cq_cond_load_one(path, c, hash, cols, npat) != 0)
			ok = 0;
	}
	if (ok && cq_cond_complete(cols, npat))
		return 0;			/* the complete pair, as always */
	if (!cq_cond_keep)
		return 1;
	/* 4.3.49: the partial pair of these readings; failing that, for a dual
	 * measurement, nothing: every read patch is then M0 only */
	memset(cq_cx, 0, sizeof(cq_cx3) * (size_t)cq_cx_npat);
	for (ok = 1, c = 0; c < 3 && ok; c++) {
		if (c == cq_cond_main)
			continue;
		cq_cond_path_partial(path, sizeof(path), hash, c);
		if (cq_cond_load_one(path, c, hash, cols, npat) != 0)
			ok = 0;
	}
	if (!ok) {
		memset(cq_cx, 0, sizeof(cq_cx3) * (size_t)cq_cx_npat);
		if (!cq_cond_keep_empty)
			return 1;
	}
	for (i = 0; i < npat; i++)		/* a patch has all of them, or none */
		if (!cq_cx_has_all(i))
			for (c = 0; c < 3; c++)
				memset(&cq_cx[i][c], 0, sizeof(cq_cx_val));
	cq_cond_resume_partial = !cq_cond_complete(cols, npat);
	return 0;
}

/* Once per session, after the instrument is known. */
static void cq_cond_for_session(inst *it, int rmode, int emis, int trans,
                                int displ, inst_opt_filter fe) {
	const char *why = NULL, *kept_why = NULL;
	int c, n = 0;
	if (!cq_cond_req || !cq_json)
		return;
	cq_cond_active = 0;
	cq_cond_keep = 0;
	cq_cond_keep_empty = 0;
	cq_cond_m0only = 0;
	cq_cond_it = NULL;
	cq_cond_replay = 0;
	cq_cond_main = fe == inst_opt_filter_D50 ? 1
	             : fe == inst_opt_filter_UVCut ? 2
	             : (fe == inst_opt_filter_none || fe == inst_opt_filter_unknown) ? 0 : -1;
	n = cq_cond_dir != NULL ? 2 : 0;
	(void)c;
	cq_cond_dual = 0;
	if (it == NULL)
		why = "instrument";
	else if (cq_dual_req && it->dtype == instI1Pro2) {
		/* the i1Pro 2 dual scan (step 1): main = the lamp pass = M0 */
		if (emis || trans || displ || (rmode != 0 && rmode != 1))
			why = "mode";
		else if (cq_cond_main != 0)
			why = "filter";
		else if (n != 2 || cq_sctx.cols == NULL || cq_sctx.npat <= 0)
			why = "files";
		/* 4.3.54 (issue 217): only a session that CONTINUES the main file (-r) may
		 * be refused because of it. Without -r chartread never reads that file and
		 * writes a new one over it, so its single scans are not being continued. */
		else if (cq_resuming && cq_dual_main_kind(cq_sctx.outname) == 1)
			why = "mixed";		/* readings of single scans in the main file */
		else if (cq_replay_active()) {
			if (!cq_replay_dual_ready())
				why = "dual_not_available";
		} else
			why = cq_dd_start(it);	/* step 2: a real i1Pro 2 */
		if (why != NULL && strcmp(why, "mode") != 0 && strcmp(why, "filter") != 0
		 && strcmp(why, "files") != 0 && strcmp(why, "mixed") != 0
		 && cq_resuming && cq_dual_main_kind(cq_sctx.outname) == 2) {
			/* 4.3.54 (issue 217): "continued" means -r; a new measurement over
			 * an old dual file is a plain refusal */
			/* 4.3.49: a dual measurement continued where this sitting cannot
			 * read the UV pass (no UV light, high resolution, ...): its
			 * record is kept and every strip read now is M0 only. Nothing
			 * is armed: the device side is off, as for any such refusal. */
			kept_why = why;
			why = NULL;
			if (cq_dd.on) {
				i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
				(void)i1pro2_cq_dual_options(cq_dd.it, 0, NULL, NULL);
				cq_dd.on = 0;
			}
		} else if (why == NULL) {
			cq_cond_replay = cq_replay_active();
			cq_cond_dual = 1;
			if (!cq_cond_replay)
				cq_cal_done_hook = cq_dd_cal_hook;
		}
	}
	else if (emis || trans || displ || (rmode != 0 && rmode != 1))
		why = "mode";
	else if (cq_cond_main < 0)
		why = "filter";
	else if (n != 2 || cq_sctx.cols == NULL || cq_sctx.npat <= 0)
		why = "files";
	else if (cq_replay_active()) {
		if (!cq_replay_cond_ready())
			why = "instrument";
		else
			cq_cond_replay = 1;
	} else if (it->dtype != instI1Pro3 || !i1pro3_cq_cond_options(it, 1))
		why = "instrument";
	if (why == NULL) {
		cq_cx_base = cq_sctx.cols;
		cq_cx_npat = cq_sctx.npat;
		if ((cq_cx = (cq_cx3 *)calloc((size_t)cq_cx_npat, sizeof(cq_cx3))) == NULL)
			why = "memory";
	}
	if (why == NULL) {
		cq_cond_it = it;
		cq_cond_active = 1;
		cq_cond_keep = 1;		/* 4.3.49: the record outlives an end */
		cq_cond_keep_empty = kept_why != NULL || cq_cond_dual;
		cq_cond_m0only = kept_why != NULL;
		if (cq_cond_resume(cq_sctx.outname, cq_cx_base, cq_cx_npat) != 0) {
			cq_cond_active = 0;
			why = "resume";
		}
	}
	if (why != NULL) {
		/* 4.3.49 (gap 3b): a dual measurement whose resume is refused (its
		 * M1 / M2 ended in an earlier session) stays a dual measurement in
		 * its own header, with why M1 / M2 ended: without it the file was
		 * written as if read by single scans, and only the pass record beside
		 * it told otherwise. Nothing else: the conditions stay off. */
		int was_dual = cq_cond_dual;
		cq_cond_keep = 0;
		cq_cond_keep_empty = 0;
		cq_cond_m0only = 0;
		if (it != NULL && !cq_replay_active() && it->dtype == instI1Pro3)
			i1pro3_cq_cond_options(it, 0);
		free(cq_cx);
		cq_cx = NULL;
		cq_cond_dual = 0;
		if (was_dual && strcmp(why, "resume") == 0 && cq_sctx.ocg != NULL) {
			char sb[32];
			snprintf(sb, sizeof(sb), "%.4f", cq_dual_scale);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCAN", "i1pro2", NULL);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCALE", sb, NULL);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCALE_SOURCE", cq_dual_source, NULL);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_WHITE", cq_dual_white, NULL);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_CHOSEN", cq_dual_chosen, NULL);
			cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_ENDED", "resume", NULL);
		}
		if (cq_dd.on) {			/* the device side off again */
			i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
			(void)i1pro2_cq_dual_options(cq_dd.it, 0, NULL, NULL);
			cq_dd.on = 0;
			cq_cal_done_hook = NULL;
		}
		cq_emit_raw("{\"event\":\"conditions\",\"active\":false,\"why\":\"%s\"}", why);
		return;
	}
	if (cq_cond_dual || kept_why != NULL) {
		char sb[32];
		snprintf(sb, sizeof(sb), "%.4f", cq_dual_scale);
		cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCAN", "i1pro2", NULL);
		cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCALE", sb, NULL);
		cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_SCALE_SOURCE", cq_dual_source, NULL);
		cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_WHITE", cq_dual_white, NULL);
		/* the person's choice: recorded, the main file stays M0 */
		cq_sctx.ocg->add_kword(cq_sctx.ocg, 0, "CHROMIQ_DUAL_CHOSEN", cq_dual_chosen, NULL);
		if (kept_why != NULL) {
			cq_emit_raw("{\"event\":\"conditions\",\"active\":false,\"why\":\"%s\","
			            "\"kept\":true}", kept_why);
			return;
		}
		cq_emit_raw("{\"event\":\"conditions\",\"active\":true,\"instrument\":\"i1pro2\","
		            "\"dual\":true,\"scale\":%s,\"scale_source\":\"%s\",\"white\":\"%s\","
		            "\"main\":\"M0\",\"extra\":[\"M1\",\"M2\"],\"chosen\":\"%s\"%s}",
		            sb, cq_dual_source, cq_dual_white, cq_dual_chosen,
		            cq_cond_resume_partial ? ",\"partial\":true" : "");
		return;
	}
	cq_emit_raw("{\"event\":\"conditions\",\"active\":true,\"instrument\":\"i1pro3\","
	            "\"main\":\"%s\",\"extra\":[\"%s\",\"%s\"]%s}",
	            cq_cond_name[cq_cond_main],
	            cq_cond_name[cq_cond_main == 0 ? 1 : 0],
	            cq_cond_name[cq_cond_main == 2 ? 1 : 2],
	            cq_cond_resume_partial ? ",\"partial\":true" : "");
}

/* Has any patch of row *r* a reading? */
static int cq_row_read(chcol **scols, int stipa, int r) {
	int i;
	for (i = 0; i < stipa; i++)
		if (scols[r * stipa + i]->rr)
			return 1;
	return 0;
}

/* Move row *fr*'s readings onto row *to*, patch for patch, in the order
 * the transfer gave them (direction and offset already applied there), and
 * leave *fr* unread. */
static void cq_move_row(chcol **scols, int stipa, int fr, int to) {
	int i, j;
	for (i = 0; i < stipa; i++) {
		chcol *s = scols[fr * stipa + i], *d = scols[to * stipa + i];
		for (j = 0; j < 3; j++)
			d->XYZ[j] = s->XYZ[j];
		d->sp = s->sp;
		d->mtype = s->mtype;
		d->mcond = s->mcond;
		d->rr = s->rr;
		cq_cx_copy(d, s);		/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
		cq_cx_clear(s);
		for (j = 0; j < 3; j++)
			s->XYZ[j] = 0.0;
		s->sp.spec_n = 0;
		s->rr = 0;
	}
}

/* CHROMIQ_EXT (Basti, 2026-10-21; Knut's run 1 of 2026-10-20): THE READING A
 * SWIPE REPLACED. Every strip the engine reads is filed under the strip it is
 * positioned on, so a swipe of strip U made with the reader on V, which was
 * already read, overwrites V's good reading before anyone is asked. When the
 * answer is then "I read strip U", moving the swipe to U used to leave V with
 * nothing: Knut's V was read at 16:01, lost at 16:06, and the profile was
 * built from 1917 of 1944 patches. So the transfer keeps a copy of the row it
 * replaces (one level: the reading just before the latest swipe), and a
 * file_as that asks for it ("earlier":"keep") puts it back on the strip the
 * swipe came off instead of leaving that strip unread. */
typedef struct {
	double XYZ[3];
	xspect sp;
	inst_meas_type mtype;
	inst_meas_cond mcond;
	int rr;
} cq_saved_patch;
static cq_saved_patch *cq_prev = NULL;	/* npat entries, by patch index */
static char *cq_prev_has = NULL;		/* per row: nz if cq_prev holds its earlier reading */
static int cq_prev_rows = 0;

/* Before a swipe is transferred onto row *r*: keep what the row holds, if
 * anything. */
static void cq_remember_row(chcol **scols, int stipa, int npat, int r) {
	int i, j, rows = (npat + stipa - 1) / stipa;
	if (cq_prev == NULL) {
		cq_prev = (cq_saved_patch *)calloc((size_t)rows * stipa, sizeof(cq_saved_patch));
		cq_prev_has = (char *)calloc((size_t)rows, 1);
		if (cq_cond_active && cq_prev_cx == NULL)	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
			cq_prev_cx = (cq_cx3 *)calloc((size_t)rows * stipa, sizeof(cq_cx3));
		if (cq_prev == NULL || cq_prev_has == NULL) {
			free(cq_prev); free(cq_prev_has);
			cq_prev = NULL; cq_prev_has = NULL;
			return;		/* no copy: a later file_as leaves the row unread, as before */
		}
		cq_prev_rows = rows;
	}
	if (r < 0 || r >= cq_prev_rows)
		return;
	cq_prev_has[r] = (char)(cq_row_read(scols, stipa, r) != 0);
	if (!cq_prev_has[r])
		return;
	for (i = 0; i < stipa && r * stipa + i < npat; i++) {
		chcol *s = scols[r * stipa + i];
		cq_saved_patch *d = &cq_prev[r * stipa + i];
		if (cq_prev_cx != NULL)		/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
			cq_cx_save(&cq_prev_cx[r * stipa + i], s);
		for (j = 0; j < 3; j++)
			d->XYZ[j] = s->XYZ[j];
		d->sp = s->sp;
		d->mtype = s->mtype;
		d->mcond = s->mcond;
		d->rr = s->rr;
	}
}

/* Put row *r*'s earlier reading back. Returns 1 when there was one. */
static int cq_restore_row(chcol **scols, int stipa, int npat, int r) {
	int i, j;
	if (cq_prev == NULL || r < 0 || r >= cq_prev_rows || !cq_prev_has[r])
		return 0;
	for (i = 0; i < stipa && r * stipa + i < npat; i++) {
		chcol *d = scols[r * stipa + i];
		cq_saved_patch *s = &cq_prev[r * stipa + i];
		if (cq_cond_active) {		/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
			if (cq_prev_cx != NULL)
				cq_cx_load(d, &cq_prev_cx[r * stipa + i]);
			else {
				cq_cond_lose("record");
				cq_cx_clear(d);		/* 4.3.49: kept record: this row M0 only */
			}
		}
		for (j = 0; j < 3; j++)
			d->XYZ[j] = s->XYZ[j];
		d->sp = s->sp;
		d->mtype = s->mtype;
		d->mcond = s->mcond;
		d->rr = s->rr;
	}
	cq_prev_has[r] = 0;
	return 1;
}

/* The copy of row *r* no longer describes a reading it could get back. */
static void cq_forget_row(int r) {
	if (cq_prev_has != NULL && r >= 0 && r < cq_prev_rows)
		cq_prev_has[r] = 0;
}

/* k85 (4.3.5 beta 9): "I read strip B" when B was swiped BACKWARDS with the
 * reader on C. The direction of a swipe is decided while the reader is on C,
 * and on a fixed-order chart it is looked for only when C reads differently
 * both ways (cq_bidi_ok): a strip C that reads alike both ways never asks,
 * so B's backward reading was filed as it came and moved onto B backwards
 * (measured on the replay instrument: dE 85 against B's colours, 0 when the
 * same swipe was taken with the reader on B). The move decides the direction
 * again, against B, under the same rule a reading taken on B would get:
 * mirrored when the instrument reads both ways, recognition is not switched
 * off, the chart allows it for B, and B's colours fit the mirrored order
 * better. Returns 1 when it mirrored the row. */
static double cq_row_mean_de(chcol **scols, int stipa, int to, int rev) {
	double sum = 0.0;
	int i, n = 0;
	for (i = 0; i < stipa; i++) {
		chcol *m = scols[to * stipa + (rev ? stipa - 1 - i : i)];
		chcol *e = scols[to * stipa + i];
		if (!m->rr)
			continue;
		double ex[3];
		sum += xyzLabDE(1.0, m->XYZ, cq_expected(ex, e->eXYZ));
		n++;
	}
	return n > 0 ? sum / (double)n : 0.0;
}

/* Reverse the order of the readings filed under row *to* (XYZ, spectra,
 * measurement type and condition, read flags): the move above when the
 * mirrored order fits better, and "Turn this strip round" (R2, 4.3.39). */
static void cq_flip_row(chcol **scols, int stipa, int to) {
	int i, j;
	for (i = 0; i < stipa / 2; i++) {
		chcol *a = scols[to * stipa + i], *b = scols[to * stipa + stipa - 1 - i];
		double t3[3];
		xspect tsp;
		inst_meas_type tm;
		inst_meas_cond tc;
		int tr;
		for (j = 0; j < 3; j++) {
			t3[j] = a->XYZ[j]; a->XYZ[j] = b->XYZ[j]; b->XYZ[j] = t3[j];
		}
		tsp = a->sp; a->sp = b->sp; b->sp = tsp;
		tm = a->mtype; a->mtype = b->mtype; b->mtype = tm;
		tc = a->mcond; a->mcond = b->mcond; b->mcond = tc;
		tr = a->rr; a->rr = b->rr; b->rr = tr;
		cq_cx_swap(a, b);		/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
	}
}

static int cq_orient_moved_row(chcol **scols, int stipa, int to, int may_flip) {
	double fwd, rev;
	if (!may_flip)
		return 0;
	fwd = cq_row_mean_de(scols, stipa, to, 0);
	rev = cq_row_mean_de(scols, stipa, to, 1);
	if (!(rev < fwd))
		return 0;
	cq_flip_row(scols, stipa, to);
	return 1;
}

static void cq_emit_patch_list(chcol **scb, int stipa);

/* R2: the strip "Turn this strip round" reversed, with its patches. */
static void cq_emit_strip_turned(chcol **scb, int stipa, const char *label) {
	if (!cq_json)
		return;
	cq_out_lock();
	fprintf(stdout, "\n{\"event\":\"strip_turned\",\"strip\":\"%s\",\"patches\":[",
	        label);
	cq_emit_patch_list(scb, stipa);
	fprintf(stdout, "]}\n");
	fflush(stdout);
	cq_out_unlock();
}

/* The strip a file_as moved, with its patches under their new locations:
 * the same per-patch schema as strip_read, so the GUI judges it as a
 * reading of that strip. */
static void cq_emit_patch_list(chcol **scb, int stipa) {
	int i;
	for (i = 0; i < stipa; i++) {
		double lab_m[3], lab_e[3], xyz[3];
		double de;
		char cond[160];
		int j;
		cq_cx_json(cond, sizeof(cond), scb[i]);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->XYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_m, xyz);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->eXYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_e, xyz);
		de = icmLabDE(lab_m, lab_e);
		fprintf(stdout,
		        "%s{\"id\":\"%s\",\"loc\":\"%s\",\"xyz\":[%.4f,%.4f,%.4f],"
		        "\"exyz\":[%.4f,%.4f,%.4f],\"de\":%.2f%s}",
		        i > 0 ? "," : "", scb[i]->id, scb[i]->loc,
		        scb[i]->XYZ[0], scb[i]->XYZ[1], scb[i]->XYZ[2],
		        scb[i]->eXYZ[0], scb[i]->eXYZ[1], scb[i]->eXYZ[2], de, cond);
	}
}

/* *frb*, when not NULL, is the row the reading came off, which got its
 * earlier reading back (2026-10-21): "restored":true and its patches as
 * "from_patches". Without it, "restored":false: that strip is unread. */
static void cq_emit_strip_filed_as(chcol **scb, int stipa, const char *label,
	const char *from, chcol **frb) {
	int i;

	if (!cq_json)
		return;

	cq_out_lock();
	if (frb != NULL) {
		fprintf(stdout,
		        "\n{\"event\":\"strip_filed_as\",\"strip\":\"%s\",\"from\":\"%s\","
		        "\"restored\":true,\"from_patches\":[", label, from);
		cq_emit_patch_list(frb, stipa);
		fprintf(stdout, "],\"patches\":[");
	} else {
		fprintf(stdout,
		        "\n{\"event\":\"strip_filed_as\",\"strip\":\"%s\",\"from\":\"%s\","
		        "\"restored\":false,\"patches\":[", label, from);
	}
	for (i = 0; i < stipa; i++) {
		double lab_m[3], lab_e[3], xyz[3];
		double de;
		char cond[160];
		int j;
		cq_cx_json(cond, sizeof(cond), scb[i]);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->XYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_m, xyz);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->eXYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_e, xyz);
		de = icmLabDE(lab_m, lab_e);
		fprintf(stdout,
		        "%s{\"id\":\"%s\",\"loc\":\"%s\",\"xyz\":[%.4f,%.4f,%.4f],"
		        "\"exyz\":[%.4f,%.4f,%.4f],\"de\":%.2f%s}",
		        i > 0 ? "," : "", scb[i]->id, scb[i]->loc,
		        scb[i]->XYZ[0], scb[i]->XYZ[1], scb[i]->XYZ[2],
		        scb[i]->eXYZ[0], scb[i]->eXYZ[1], scb[i]->eXYZ[2], de, cond);
	}
	fprintf(stdout, "]}\n");
	fflush(stdout);
	cq_out_unlock();
}

/* CHROMIQ_EXT: per-patch events for engine-driven patch-by-patch (spot) mode.
 * `spot_ready` announces the patch the read loop is now sitting on (so the
 * GUI can highlight it and offer a jump); `patch_read` carries the measured
 * value after a good read — the same schema as one element of a strip_read's
 * patches[], so the GUI's split view / hover tile is fed identically. */
static void cq_emit_spot_ready(chcol *c, int read_done, int all_done) {
	if (!cq_json)
		return;
	cq_emit_raw("{\"event\":\"spot_ready\",\"id\":\"%s\",\"loc\":\"%s\","
	            "\"read\":%s,\"all_done\":%s,\"exyz\":[%.4f,%.4f,%.4f]}",
	            c->id, c->loc, read_done ? "true" : "false",
	            all_done ? "true" : "false",
	            c->eXYZ[0], c->eXYZ[1], c->eXYZ[2]);
}

static void cq_emit_patch_read(chcol *c) {
	double lab_m[3], lab_e[3], xyz[3], de;
	char cond[160];
	int j;
	if (!cq_json)
		return;
	for (j = 0; j < 3; j++)
		xyz[j] = c->XYZ[j] / 100.0;
	icmXYZ2Lab(&icmD50, lab_m, xyz);
	for (j = 0; j < 3; j++)
		xyz[j] = c->eXYZ[j] / 100.0;
	icmXYZ2Lab(&icmD50, lab_e, xyz);
	de = icmLabDE(lab_m, lab_e);
	cq_cx_json(cond, sizeof(cond), c);
	cq_emit_raw("{\"event\":\"patch_read\",\"id\":\"%s\",\"loc\":\"%s\","
	            "\"xyz\":[%.4f,%.4f,%.4f],\"exyz\":[%.4f,%.4f,%.4f],\"de\":%.2f%s}",
	            c->id, c->loc,
	            c->XYZ[0], c->XYZ[1], c->XYZ[2],
	            c->eXYZ[0], c->eXYZ[1], c->eXYZ[2], de, cond);
}

/* CHROMIQ_EXT: whole-chart / whole-sheet result for XY and chart modes, which
 * read many patches at once. Same per-patch schema as strip_read's patches[],
 * so the GUI fills the split/tile for every read patch in one go. Padding
 * patches (id "0") are skipped. */
static void cq_emit_chart_read(const char *event, chcol **scols, int npat) {
	int i, j, first = 1;
	if (!cq_json)
		return;
	cq_out_lock();		/* #202: one whole line, see cq_emit_raw */
	fprintf(stdout, "\n{\"event\":\"%s\",\"patches\":[", event);
	for (i = 0; i < npat; i++) {
		double lab_m[3], lab_e[3], xyz[3], de;
		if (scols[i]->rr == 0 || strcmp(scols[i]->id, "0") == 0)
			continue;			/* unread or padding */
		for (j = 0; j < 3; j++)
			xyz[j] = scols[i]->XYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_m, xyz);
		for (j = 0; j < 3; j++)
			xyz[j] = scols[i]->eXYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, lab_e, xyz);
		de = icmLabDE(lab_m, lab_e);
		fprintf(stdout,
		        "%s{\"id\":\"%s\",\"loc\":\"%s\",\"xyz\":[%.4f,%.4f,%.4f],"
		        "\"exyz\":[%.4f,%.4f,%.4f],\"de\":%.2f}",
		        first ? "" : ",", scols[i]->id, scols[i]->loc,
		        scols[i]->XYZ[0], scols[i]->XYZ[1], scols[i]->XYZ[2],
		        scols[i]->eXYZ[0], scols[i]->eXYZ[1], scols[i]->eXYZ[2], de);
		first = 0;
	}
	fprintf(stdout, "]}\n");
	fflush(stdout);
	cq_out_unlock();
}

/* CHROMIQ_EXT: misalignment safety net (opt-in, #50). After a strip is read,
 * if it fits its expected colours badly, probe small ±offsets to see whether a
 * shift gives a dramatically better match — the signature of the reader locking
 * the patch grid one square off. Detection only: a real one-patch misread loses
 * a patch (it read the paper gap), which re-indexing can't restore, so we only
 * REPORT the offset and let the GUI offer a re-measure. Conservative by
 * construction — probes only strips that fit badly, and accepts a shift only
 * when it is BOTH absolutely good AND far better than the current alignment, so
 * a legitimately vivid strip (high dE at every offset) never trips it. */
#define CQ_MIS_TRIGGER_DE 12.0   /* probe only if base mean dE >= this   */
/* A shift must reach at least this fit. IT WAS 6.0, AND THAT MADE THE NET
 * BLIND ON PAPER (#210). The expected values are the .ti2's design colours,
 * not the printer's: on a real print even the CORRECT alignment of a strip
 * misses them by 10 to 26 dE mean (Canon SELPHY, i1Pro 3). Two strips of that
 * chart read one patch out fit 15.6 and 19.8 once realigned, against 78.4 and
 * 63.2 as read, and the net said nothing. Replayed on 192 strips of real
 * measurements (i1Pro 2, ColorMunki, i1Pro 3): the three #210 misreads are
 * reported and none of the other 189 strips is; and every real strip slipped
 * by one patch on purpose is reported at 35 (175 of 175; 6.0 reported none
 * of them). The ratio below is what tells a slip from a vivid
 * strip; this bar only asks for a fit a real print reaches. */
#define CQ_MIS_GOOD_DE    35.0
#define CQ_MIS_RATIO       0.5   /* ...and be <= this fraction of base    */
#define CQ_MIS_MAX_OFF     2

/* Mean dE of assigning scb[i] <- vals[i+skipp+boff+off] (mirrored when bdir),
 * over the in-range patches only; *n_valid returns the overlap count. */
static double cq_strip_mean_de_at(ipatch *vals, int navail, chcol **scb,
                                  int stipa, int skipp, int boff, int off,
                                  int bdir, int *n_valid) {
	double sum = 0.0;
	int i, j, cnt = 0;

	for (i = 0; i < stipa; i++) {
		double labm[3], labe[3], xyz[3], de;
		int ix = i + skipp + boff + off;
		if (bdir != 0)
			ix = stipa - 1 - ix;              /* mirror as the transfer does */
		if (ix < 0 || ix >= navail || vals[ix].XYZ_v == 0)
			continue;                          /* out of range / unread -> skip */
		for (j = 0; j < 3; j++)
			xyz[j] = vals[ix].XYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, labm, xyz);
		for (j = 0; j < 3; j++)
			xyz[j] = scb[i]->eXYZ[j] / 100.0;
		icmXYZ2Lab(&icmD50, labe, xyz);
		de = icmLabDE(labm, labe);
		sum += de;
		cnt++;
	}
	if (n_valid != NULL)
		*n_valid = cnt;
	return cnt > 0 ? sum / (double)cnt : 1e9;
}

/* Returns the detected shift (0 = looks aligned) and fills the base/best mean. */
static int cq_detect_misalign(ipatch *vals, int navail, chcol **scb, int stipa,
                              int skipp, int boff, int bdir,
                              double *base_mean, double *best_mean,
                              int *best_flip) {
	int off, nv, best_off = 0, flip, dir;
	double m0, m;

	m0 = cq_strip_mean_de_at(vals, navail, scb, stipa, skipp, boff, 0, bdir, &nv);
	*base_mean = *best_mean = m0;
	*best_flip = 0;
	if (m0 < CQ_MIS_TRIGGER_DE)               /* good enough -> nothing to do */
		return 0;
	/* BOTH DIRECTIONS (#210). A slipped strip fits its design badly either
	 * way, so the direction chartread settled on is a coin toss between two
	 * poor fits: on the #210 chart it filed one slipped strip as reversed,
	 * and probing that direction alone found nothing. A strip swiped from
	 * the far end AND a patch out (strip 13 there: 64.7 as read, 11.8
	 * reversed one patch back) is only found from the other direction. */
	for (flip = 0; flip < 2; flip++) {
		dir = flip ? !bdir : bdir;
		for (off = -CQ_MIS_MAX_OFF; off <= CQ_MIS_MAX_OFF; off++) {
			if (off == 0)
				continue;
			m = cq_strip_mean_de_at(vals, navail, scb, stipa, skipp, boff, off, dir, &nv);
			if (nv < stipa - CQ_MIS_MAX_OFF - 1)  /* need real overlap, no fluke win */
				continue;
			if (m < *best_mean) {
				*best_mean = m;
				best_off = off;
				*best_flip = flip;
			}
		}
	}
	if (best_off != 0
	 && *best_mean <= CQ_MIS_GOOD_DE
	 && *best_mean <= m0 * CQ_MIS_RATIO)
		return best_off;
	return 0;
}

/* CHROMIQ_EXT (2026-12-31): WHICH ROW WAS READ, AND WHICH WAY ROUND. ArgyllCMS's own
 * search with ChromIQ's marked changes, moved out of read_strips word for word, so
 * the check right after the first pass of an i1Pro 2 dual strip (cq_pass_one_check)
 * asks exactly what is asked after both passes. */
typedef struct {
	int boroi, boff, bdir;		/* best row overall, its offset and direction */
	double bcorr, werror;		/* its correlation and worst patch */
	int xboff, xbdir;			/* the same for the expected row */
	double xbcorr, xwerror;
	double xdcorr[2];			/* (R1) the expected row's best fit per direction */
	int dirrg;					/* 1 = forward, 2 = fwd & bwd */
	int n;						/* patches compared */
} cq_fit;

static void cq_fit_strip(cq_fit *f, ipatch *vals, int skipp, chcol **scols, int totpa,
                         int stipa, int oroi, int rand, int disbidi,
                         inst2_capability cap2, instType dtype) {
	int choroi, toff, dir, i, loff = 0, hoff = 0;	/* DTP51 offset test range */
	double corr;
	chcol **scb;

	memset(f, 0, sizeof(*f));
	f->boroi = -1;
	f->dirrg = 1;
	f->bcorr = f->xbcorr = f->xdcorr[0] = f->xdcorr[1] = 1e9;

	if (((rand && disbidi == 0) || disbidi == 2
	     /* CHROMIQ_EXT (F7-R): also for fixed-order charts
	      * when this row is distinguishable from its own
	      * reverse — recognition only, never rejection. */
	     || (cq_json && !rand && disbidi == 0 && cq_bidi_ok(oroi)))
	 && (cap2 & inst2_bidi_scan))
		f->dirrg = 2;			/* Enable bi-directional strip recognition */

	/* DTP51 has a nasty habit of misaligning test squares by +/- 1 */
	/* See if this might have happened */
	if (dtype == instDTP51) {
		loff = -1;
		hoff = 1;
	}

	/* Explore the rows */
	for (choroi = 0; choroi < totpa; choroi++) {

		/* Explore strip direction */
		for (dir = 0; dir < f->dirrg; dir++) {
			double pwerr;	/* This rows worst error */
			scb = &scols[choroi * stipa];

			/* Explore off by +/-1 error for DTP51 */
			for (toff = loff; toff <= hoff; toff++) {
				double ynorm = 1.0, ex[3];

				/* Compute a Y scaling value to give correlation */
				/* a chance for absolute readings */
				if (vals[skipp+toff].XYZ_v != 0) {
					double refnorm = 0.0;
					ynorm = 0.0;
					for (i = 0; i < stipa; i++) {
						int ix = i+skipp+toff;
						if (dir != 0)
							ix = stipa - 1 - ix;
						refnorm += cq_expected(ex, scb[i]->eXYZ)[1];
						ynorm += vals[ix].XYZ[1];
					}
					if (fabs(ynorm) > 1e-6)
						ynorm = refnorm/ynorm;
					else
						ynorm = 1.0;
				}

				/* Compare just sample patches (not padding Max/Min) */
#ifdef USESTRDELTA
				for (pwerr = corr = 0.0, f->n = 0, i = 0; i < (stipa-1); i++, f->n++)
#else
				for (pwerr = corr = 0.0, f->n = 0, i = 0; i < stipa; i++, f->n++)
#endif
				{
					double vcorr;
					int ix = i+skipp+toff, ix1 = ix+1;
					if (dir != 0) {
						ix = stipa - 1 - ix;
						ix1 = stipa - 1 - ix1;
					}
					if (vals[ix].XYZ_v == 0)
						error("Instrument didn't return XYZ value");
#ifdef USESTRDELTA
					vcorr = xyzLabcorr(vals[ix].XYZ, scb[i]->eXYZ,
					                   vals[ix1].XYZ, scb[i+1]->eXYZ);
#else
					vcorr = xyzLabDE(ynorm, vals[ix].XYZ, cq_expected(ex, scb[i]->eXYZ));
#endif
//printf("DE %f from vals[%d] %f %f %f and scols[%d] %f %f %f\n", vcorr, ix, vals[ix].XYZ[0], vals[ix].XYZ[1], vals[ix].XYZ[2], i + choroi * stipa, scb[i]->eXYZ[0], scb[i]->eXYZ[1], scb[i]->eXYZ[2]);
					corr += vcorr;
					if (vcorr > pwerr)	/* Worsed patch error */
						pwerr = vcorr;
				}
				corr /= (double)f->n;
#ifdef DEBUG
				printf("  Strip %d dir %d offset %d correlation = %f worsterror = %f\n",choroi,dir,toff,corr,pwerr);

#endif
				/* If this is the expected strip, */
				/* note correlation and best fit to off by 1 and direction */
				if (choroi == oroi && corr < f->xdcorr[dir])
					f->xdcorr[dir] = corr;	/* CHROMIQ_EXT (R1) */
				if (choroi == oroi && corr < f->xbcorr) { 
					f->xbcorr = corr;		/* Expected strip correlation */
					f->xboff = toff;
					f->xbdir = dir;
					f->xwerror = pwerr;	/* Expected passes worst error */
				}

				/* Best overall matched strip correlation */
				if (corr < f->bcorr) {
					f->boroi = choroi;
					f->bcorr = corr;
					f->boff = toff;
					f->bdir = dir;
					f->werror = pwerr;
				}
			}
		}
	}

}

/* The wrong-strip check's own rule (F7-R, 4.3.129), asked at both moments. */
static int cq_seems_other_strip(const cq_fit *f, int oroi, int rand, int accurate_expd,
                                int emit_warnings) {
	return (cq_wrong_strip >= 0 ? cq_wrong_strip : emit_warnings != 0)
	    && (rand || (cq_json && cq_elig(oroi)))
	    && f->boroi != oroi			/* Looks like the wrong strip */
	    && (cq_wrong_strip < 0
	     || cq_other_strip_fits(rand, accurate_expd, f->n, f->bcorr, f->xbcorr));
}

/* Filed with the expected row's own direction and figures although another row
 * fits a little better: R1 (4.3.39) or 4.3.129, explained in read_strips. */
static int cq_files_as_own(const cq_fit *f, int oroi, int rand) {
	return f->boroi != oroi
	    && ((cq_json && !rand && f->dirrg == 2
	      && f->xdcorr[f->xbdir] <= CQ_OWN_DIR_RATIO * f->xdcorr[1 - f->xbdir])
	     || cq_wrong_strip > 0);
}

/* CHROMIQ_EXT (2026-12-31): THE FIRST PASS OF A DUAL STRIP, LOOKED AT AT ONCE. The
 * lamp pass alone holds everything the checks after both passes look at (vals: the
 * UV pass goes into cq_dd's own record and never changes them), so they are asked
 * here too, by the same functions: which row it is, which way round it would be
 * filed, the misalignment net. Event "dual_pass_one": the strip_read it would
 * become, with "other" (the strip it looks like, "" none). NOTHING IS DECIDED OR
 * FILED HERE and nothing goes to the instrument: the app runs its own checks on
 * the patches and may answer dual_pass with {"cmd":"dual_pass_one_wrong"}. */
static void cq_pass_one_check(ipatch *vals, int navail, int skipp, chcol **scols, int totpa,
                              int stipa, int oroi, const char *label, alphix *paix, int rand,
                              int disbidi, inst2_capability cap2, instType dtype,
                              int accurate_expd, int emit_warnings) {
	cq_fit f;
	chcol **scb = &scols[oroi * stipa], *rd, **rp;
	char extra[96];
	double base_de = 0.0, best_de = 0.0;
	int i, j, mis = 0, flipped = 0, boff, bdir;
	char *mm = NULL;

	if (!cq_json || dtype == instDTP51)
		return;
	for (i = 0; i < stipa; i++)
		if (i + skipp >= navail || vals[i + skipp].XYZ_v == 0)
			return;				/* never an error over the open ruler stream */
	cq_fit_strip(&f, vals, skipp, scols, totpa, stipa, oroi, rand, disbidi, cap2, dtype);
	if (cq_seems_other_strip(&f, oroi, rand, accurate_expd, emit_warnings)) {
		mm = paix->aix(paix, f.boroi);
		boff = f.xboff;
		bdir = f.xbdir;
	} else if (cq_files_as_own(&f, oroi, rand)) {
		boff = f.xboff;
		bdir = f.xbdir;
	} else {
		boff = f.boff;
		bdir = f.bdir;
	}
	rd = (chcol *)calloc((size_t)stipa, sizeof(chcol));
	rp = (chcol **)calloc((size_t)stipa, sizeof(chcol *));
	if (rd != NULL && rp != NULL) {
		for (i = 0; i < stipa; i++) {	/* the transfer in read_strips, into a copy */
			int ix = i + skipp + boff;
			if (bdir != 0)
				ix = stipa - 1 - ix;
			rd[i] = *scb[i];
			for (j = 0; j < 3; j++)
				rd[i].XYZ[j] = vals[ix].XYZ[j];
			rp[i] = &rd[i];
		}
		if (cq_safenet)
			mis = cq_detect_misalign(vals, navail, scb, stipa, skipp, boff, bdir,
			                         &base_de, &best_de, &flipped);
		snprintf(extra, sizeof(extra), ",\"other\":\"%s\",\"offset\":%d,\"other_direction\":%s",
		         mm != NULL ? mm : "", mis, flipped ? "true" : "false");
		cq_emit_strip("dual_pass_one", extra, rp, stipa, label, bdir, f.bcorr, f.xbcorr,
		              f.xwerror, rand || cq_elig(oroi), mis);
	}
	free(rd);
	free(rp);
	free(mm);
}

/* JSON-mode replacement for the blocking error/confirm prompts: identical
 * key semantics, but the answer arrives as a command, never from the
 * console (stdin belongs to the command channel in JSON mode). */
static int cq_prompt_char(void) {
	cq_dd_rlog_flush();		/* 4.3.134: the question is out, the helper waits */
	cq_strip_light_flush();		/* 4.3.148 */
	if (cq_json)
		return cq_wait_char();
	empty_con_chars();
	return next_con_char();
}

/* Mirror of instappsup.c's private `uicontext` struct — layout pinned to
 * the vendored Argyll 3.5.0 (PROVENANCE.md); re-verify on any Argyll bump.
 * Needed so cq_uicallback can classify keys through the SAME uih table and
 * cut slot the default callback uses — inst_get_uih_char() then works
 * unchanged downstream. */
typedef struct {
	int emit_ret;
	int cut;
	int uih[256];
} cq_uicontext_mirror;

/* CHROMIQ_EXT #159: instruments ChromIQ drives itself. Matched case-insensitively
 * on the whole keyword so a substring cannot smuggle one in. Kept as a list
 * because more may follow; each must also be registered on the Python side. */
static const char *cq_external_instruments[] = { "CR30", NULL };
static int cq_external_instrument_named = 0;

static int cq_is_external_instrument(const char *name) {
	int i, j;
	if (name == NULL)
		return 0;
	for (i = 0; cq_external_instruments[i] != NULL; i++) {
		const char *w = cq_external_instruments[i];
		for (j = 0; name[j] != '\0' && w[j] != '\0'; j++)
			if (tolower((unsigned char)name[j]) != tolower((unsigned char)w[j]))
				break;
		if (name[j] == '\0' && w[j] == '\0')
			return 1;
	}
	return 0;
}

/* Label a goto command arrived for; consumed at the strip menu. */
static char cq_goto_target[16] = "";
/* Set when a goto repositioned the menu without a reading. */
static int cq_jumped = 0;
/* CHROMIQ_EXT (Knut #182 6102031563): the two labels of a file_as command,
 * consumed at the strip menu ('m'). */
static char cq_file_from[16] = "";
static char cq_turn_strip[16] = "";	/* R2: {"cmd":"turn"}'s strip */
static char cq_file_to[16] = "";
/* ...and whether the strip it came off gets its earlier reading back
 * ("earlier":"keep", 2026-10-21). */
static int cq_file_keep = 0;

/* Recognition figures of the last accepted strip, captured where the
 * sweep computes them (inner scope) for the strip_read event emitted
 * after the transfer (outer scope). */
static double cq_last_bcorr = 0.0, cq_last_xbcorr = 0.0, cq_last_werror = 0.0;

/* CHROMIQ_EXT (agent 30, 2026-10-23): the last inst_armed answer of the wait
 * that is ending was a command or an abort, not a trigger. The i1Pro and
 * ColorMunki drivers call inst_triggered after their wait loop however it
 * ended (i1pro_imp.c:3049, munki_imp.c:2132), so a goto at an armed strip
 * reached the GUI as {"event":"scan_started"} with nothing scanned: Basti's
 * ColorMunki, 2026-10-23, after Continue at the end of the chart. */
static int cq_wait_left_by_command = 0;

/* JSON-mode uicallback: identical classification to def_uicallback, with
 * the command queue as the key source. The console is never polled in
 * JSON mode — stdin belongs to the command channel. */
inst_code cq_uicallback(void *cntx, inst_ui_purp purp) {
	cq_uicontext_mirror *p = (cq_uicontext_mirror *)cntx;

	if (purp == inst_triggered) {
		/* CHROMIQ_EXT: the instrument has just fired — this is the moment the
		 * swipe actually begins, as opposed to `strip_ready`, which is emitted
		 * while the user is still positioning the head. Timing a strip from
		 * here to its `strip_read` gives the TRUE time the scan took, which is
		 * the only honest basis for judging reading pace in strip mode: the
		 * instrument returns the whole strip at once, so there are no per-patch
		 * events to time (#131, Knut 2026-07-26). */
		/* ...but not when the wait was left by a command (a goto, a hold,
		 * done, quit): nothing was triggered and nothing will be read. */
		if (cq_json && !cq_wait_left_by_command)
			cq_emit_raw("{\"event\":\"scan_started\"}");
		if (!cq_wait_left_by_command)
			cq_red_note_press();		/* 4.3.130: nothing unless a red went out */
		/* Button gestures: the first press of a possible group. Not when
		 * the wait was left by a command: nobody pressed anything. */
		if (cq_json && !cq_wait_left_by_command)
			cq_press_note_trigger();
		cq_wait_left_by_command = 0;
		return inst_ok;
	}
	if (purp == inst_armed)
		cq_wait_left_by_command = 0;	/* a new poll of the wait */

	/* CHROMIQ_EXT (4.3.72): a Stop kept during a dual strip's second-pass
	 * wait (cq_dd_strip) leaves the wait when the press did not come in
	 * time. Before any key: nothing is triggered and nothing is sent. */
	if (purp == inst_armed && cq_dd_end_key != 0 && cq_dd_end_by > 0.0
	 && cq_now_ms() > cq_dd_end_by) {
		p->cut = cq_dd_end_key;
		cq_wait_left_by_command = 1;
		return inst_user_abort;
	}

	/* CHROMIQ_EXT (item 43): the spot session ends cleanly when the app is
	 * gone (its end of the pipe closed) while the instrument waits for a
	 * press: the wait is left, the session closes the instrument itself
	 * (cq_ss_end) instead of the exit guard ending the process. Only the
	 * spot session; every other mode keeps the guard's ending. */
	if (cq_spot_session && cq_stdin_eof && purp == inst_armed) {
		cq_wait_left_by_command = 1;
		return inst_user_abort;
	}

	/* CHROMIQ_EXT: a calibration the user asked for becomes the 'k' command
	 * HERE and nowhere else: only while the instrument is armed and waiting
	 * for the next strip or patch, and only while that loop holds the gate
	 * open (cq_cal_gate_set). A request made during a swipe therefore waits
	 * for the next prompt instead of being read as "retry" by whatever
	 * question comes first, and the whole-sheet loop never sees it.
	 *
	 * A KEY THAT IS ALREADY WAITING GOES FIRST (review 2026-10-03). The GUI
	 * sends a request it held during a swipe at the strip_ready that may also
	 * carry an automatic move (guided refinement's goto, the move after a
	 * read, a post-retry key). Taken first, the request opened its placement
	 * prompt, which drops a waiting key as stale, so the move was lost and the
	 * reader re-offered the strip it had just read. Now the key is acted on,
	 * the loop comes back here at the strip or patch it moved to, and the
	 * calibration runs there. */
	if (purp == inst_negcoms || purp == inst_armed || purp == inst_measuring) {
		int c = cq_cmd_take_key();
		/* CHROMIQ_EXT: the i1Pro 2 lights' result (Beta), only in the armed
		 * wait and only when no key is waiting: the driver polls this before
		 * any trigger of the next reading, on this thread, so nothing is ever
		 * sent during a measurement; and the driver refuses it once the
		 * button has been pressed for that reading. */
		if (purp == inst_armed && c == CQ_KEY_NONE)
			cq_lights_second_pass_poll();	/* 4.3.52: nothing unless a blue is due */
		if (purp == inst_armed && cq_red_state < 0) {	/* 4.3.130: the red's write failed */
			p->cut = 0x1b;
			cq_wait_left_by_command = 1;
			return inst_user_abort;
		}
		if (purp == inst_armed && c == CQ_KEY_NONE && cq_lights_poll != NULL)
			cq_lights_poll();
		/* CHROMIQ_EXT: a resume belongs to the pause between pages and
		 * nowhere else; here its low byte would be a trigger. */
		if (c == CQ_KEY_RESUME)
			c = CQ_KEY_NONE;
		/* CHROMIQ_EXT: hold here ({"cmd":"hold"}), only at an armed strip
		 * or patch whose loop registered 'h' as a command. Anywhere
		 * else it is dropped: as a raw byte it would be a trigger. */
		if (c == CQ_KEY_HOLD)
			c = (purp == inst_armed && (p->uih['h'] & DUIH_CMND))
			    ? 'h' : CQ_KEY_NONE;
		if (c == CQ_KEY_NONE && purp == inst_armed && cq_cal_take_request()) {
			p->cut = 'k';
			cq_wait_left_by_command = 1;
			return inst_user_abort;
		}
		if (c == CQ_KEY_GOTO) {
			strncpy(cq_goto_target, cq_take_goto(), sizeof(cq_goto_target) - 1);
			cq_goto_target[sizeof(cq_goto_target) - 1] = '\0';
			c = 'g';			/* classified as DUIH_CMND by the uih table */
		}
		if (c == CQ_KEY_TURN) {
			/* R2: only where the strip loop registered 'u' as a command
			 * (JSON strip mode): anywhere else 'u' would be a trigger. */
			if (p->uih['u'] & DUIH_CMND) {
				strncpy(cq_turn_strip, cq_take_goto(), sizeof(cq_turn_strip) - 1);
				cq_turn_strip[sizeof(cq_turn_strip) - 1] = '\0';
				c = 'u';
			} else {
				c = CQ_KEY_NONE;
			}
		}
		if (c == CQ_KEY_FILE_AS) {
			/* Only where the strip loop registered 'm' as a command: anywhere
			 * else 'm' would be a trigger and start a read. */
			if (p->uih['m'] & DUIH_CMND) {
				strncpy(cq_file_from, cq_take_goto(), sizeof(cq_file_from) - 1);
				cq_file_from[sizeof(cq_file_from) - 1] = '\0';
				strncpy(cq_file_to, cq_take_file_as(), sizeof(cq_file_to) - 1);
				cq_file_to[sizeof(cq_file_to) - 1] = '\0';
				cq_file_keep = cq_take_file_as_keep();
				c = 'm';
			} else {
				c = CQ_KEY_NONE;
			}
		}
		if (c != CQ_KEY_NONE) {
			p->cut = c;
			c = p->uih[c & 0xff];
			if (c & (DUIH_ABORT | DUIH_TERM | DUIH_CMND)) {
				if (purp == inst_armed)
					cq_wait_left_by_command = 1;
				return inst_user_abort;
			}
			if (c & DUIH_TRIG)
				return inst_user_trig;
		}
	}
	return inst_ok;
}

/* CHROMIQ_EXT (4.3.49): the i1Pro 2 dual scan by hand. While the second pass
 * (UV light) of a strip is due, a command that would move the reader or
 * change a strip (goto, forward, back, next unread, "I read strip B", turn
 * round) is HELD: the strip's first pass opened a ruler stream that only the
 * UV pass's trigger ("ruler end", 0x0209, the only recorded form) closes, so
 * leaving the wait would end M1 / M2 for the session (the next lamp pass
 * could not start a stream). The key is forgotten (the GUI is told, event
 * dual_pass_held, and the person chooses again after the pass) and the wait
 * goes on. Returns the key, or 0 when the waiting key is anything else: Esc,
 * quit, done and hold are kept until the press since 4.3.72 (cq_dd_end_take,
 * cq_dd_strip), never forgotten. Nothing is sent to
 * the instrument: the wait was left before any trigger (i1pro_imp_measure
 * returns before its dark reading on an abort). */
static int cq_dd_held_command(void) {
	cq_uicontext_mirror *u = (cq_uicontext_mirror *)inst_get_uicontext();
	int ch;
	if (u == NULL)
		return 0;
	ch = u->cut & 0xff;
	if (!(u->uih[ch] & DUIH_CMND))
		return 0;
	switch (ch) {
	case 'f': case 'F': case 'b': case 'B': case 'n': case 'N':
	case 'g': case 'G': case 'm': case 'u':
		break;
	default:
		return 0;
	}
	u->cut = 0;
	cq_goto_target[0] = '\0';
	cq_turn_strip[0] = '\0';
	cq_file_from[0] = cq_file_to[0] = '\0';
	cq_file_keep = 0;
	return ch;
}

/* CHROMIQ_EXT (4.3.72, helper 2026-11-29a): any other key that left the
 * second-pass wait of a dual strip (Esc / quit, done, hold, ...): taken out
 * of the uicontext and returned, so that the wait goes on until the press
 * closes the ruler stream; cq_dd_strip puts it back afterwards, and the strip
 * loop then acts on it exactly as if it had come at the wait. 0 = there is
 * no waiting key (the wait ended some other way). */
static int cq_dd_end_take(void) {
	cq_uicontext_mirror *u = (cq_uicontext_mirror *)inst_get_uicontext();
	int ch;
	if (u == NULL || (ch = u->cut & 0xff) == 0)
		return 0;
	if (!(u->uih[ch] & (DUIH_ABORT | DUIH_TERM | DUIH_CMND)))
		return 0;
	u->cut = 0;
	return ch;
}

/* how long the press is waited for after such a key (CQ_DD_END_PRESS_MS; the
 * fake-USB test may shorten it, never a shipped build) */
static int cq_dd_end_press_ms(void) {
	int ms = CQ_DD_END_PRESS_MS;
#ifdef CQ_FAKE_USB_TEST
	const char *e = getenv("CQ_DD_END_PRESS_MS");
	if (e != NULL && atoi(e) > 0)
		ms = atoi(e);
#endif
	return ms;
}

/* ... and put back (the strip loop's inst_get_uih_char reads it) */
static void cq_dd_end_give_back(int ch) {
	cq_uicontext_mirror *u = (cq_uicontext_mirror *)inst_get_uicontext();
	if (u != NULL && ch != 0)
		u->cut = ch;
}
/* ========================================================= */


/* CHROMIQ_EXT (#202): the instrument's ready-to-scan moment, in JSON mode.
 *
 * Argyll calls this from the delayed_scan_ready helper THREAD (inst.c:1122),
 * about 0.7 s after the button on an i1Pro (200 ms + 0.5 s lamp time), which
 * is when the instrument starts sampling and the user may start to slide.
 *
 * The beep is EXACTLY the one the driver plays when no callback is registered,
 * msec_beep(<delay>, 1000, 200) with the delay already spent: Knut keeps
 * Argyll's sound (Q2) at Argyll's moment (5943350639). It is called directly,
 * not through normal_beep(), which this file redirects.
 *
 * The event line goes out through cq_emit_raw, which holds stdout's lock for
 * the whole line, so it cannot split a strip_read the main thread is writing.
 *
 * B1 (Basti, 2026-10-21): a press of the instrument's button, which the
 * i1Pro, i1Pro 3 and ColorMunki drivers' switch threads report here whenever
 * no scan is waiting for it (i1pro_imp.c:11163, i1pro3_imp.c:4969,
 * munki_imp.c:8491), is passed on as {"event":"switch"} -- but ONLY while
 * the strip loop waits at the misread prompt (cq_switch_gate_set). The GUI
 * turns it into its own Retry; nothing here acts on it. Every other event
 * (mconf, a press anywhere else) is ignored, as it was with no callback. */
void cq_event_callback(void *cntx, inst_event_type event) {
	(void)cntx;
	if (event == inst_event_switch) {
		/* Button gestures (2026-10-25): with them on, every press is timed
		 * and grouped instead (cq_press_from_driver); a group that is one
		 * press is reported as {"event":"switch"} exactly as below, after
		 * the wait for a further press. Off, nothing here changes. */
		if (cq_press_from_driver())
			return;
		if (cq_switch_gate_open())
			cq_emit_simple("switch");
		return;
	}
	if (event != inst_event_scan_ready)
		return;
	/* EMIT FIRST, THEN BEEP. On Windows msec_beep(0, ...) is Beep(), which
	 * returns only after the 200 ms tone: beeping first delivered scan_ready
	 * 0.2 s late and timed every strip 0.2 s short, so a strip within the
	 * limit could read "Too fast" (review P_review2_beta1, P-202-1). macOS and
	 * Linux beep asynchronously, so the order changes nothing there. */
	cq_emit_raw("{\"event\":\"scan_ready\"}");
	/* CHROMIQ_EXT: CHROMIQ_ENGINE_MUTE silences this beep for scripted runs
	 * (drivers and hand-test scripts, which must play no sound). Unset, as
	 * the app always runs it, nothing changes. */
	{
		static int mute = -1;
		if (mute < 0)
			mute = getenv("CHROMIQ_ENGINE_MUTE") != NULL;
		if (mute)
			return;
	}
	msec_beep(0, 1000, 200);
}

#ifdef TEST_EVENT_CALLBACK
void test_event_callback(void *cntx, inst_event_type event) {
	a1logd(g_log,0,"Got event_callback with 0x%x\n",event);

	if (event == inst_event_scan_ready)
		normal_beep();
}
#endif

/* CHROMIQ_EXT B1: can the instrument's button answer the misread prompt?
 * Only where the driver runs a switch thread that reports a press outside
 * a scan (the i1Pro line, i1Pro 3 / 3 Plus included, and the ColorMunki),
 * and only when the strip was armed for the switch (uswitch != 0). The
 * DTP20/22/41 and the SpectroScan advertise a switch trigger but have no such
 * thread, so their presses never reach cq_event_callback. The replay
 * instrument is an i1Pro (cq_new_replay_inst). */
static int cq_button_retry_ok(inst *it, int uswitch) {
	devType t;
	if (uswitch == 0 || it == NULL)
		return 0;
	t = it->dtype;
	return t == instI1Pro || t == instI1Pro2 || t == instI1Pro3
	    || t == instColorMunki;
}

/* CHROMIQ_EXT: button gestures (Basti, 2026-10-25; jctay, forum 149841).
 *
 * Switched on for a session only when the GUI asked for them (--gestures)
 * AND the instrument can report presses (cq_button_retry_ok). Announced once
 * as {"event":"gestures","active":b} so the GUI knows; without --gestures
 * nothing is emitted and nothing here runs. */
static void cq_gestures_for_session(inst *it, int uswitch, const char *unit) {
	int ok;
	if (!cq_json || cq_gesture_ms <= 0)
		return;
	ok = cq_button_retry_ok(it, uswitch);
	cq_gesture_activate(ok);
	cq_emit_raw("{\"event\":\"gestures\",\"active\":%s,\"unit\":\"%s\","
	            "\"wait_ms\":%d}", ok ? "true" : "false", unit, cq_gesture_ms);
}

/* CHROMIQ_EXT: the instrument is always let go (hand test, 2026-10-25; see
 * chromiq_ext.h). Every path that ends a session closes the instrument with
 * it->del(it), and that close is where a real ColorMunki could block for
 * ever. So it->del is wrapped once, in JSON mode: the wrapper arms the exit
 * deadline and then closes as before. A close that returns in time changes
 * nothing; one that blocks ends with the process, which frees the device. */
static void (*cq_real_del)(inst *p) = NULL;

static void cq_lights_forget(void);

static void cq_guarded_del(inst *p) {
	/* The i1Pro 2 lights: nothing may reach the instrument through the
	 * command queue once it is being closed (the close itself switches the
	 * lights off, i1pro_imp.c del_i1proimp). */
	cq_lights_forget();
	cq_usbwatch_forget();	/* 4.3.36: the originals back before the close */
	cq_exit_close_begin();
	if (cq_real_del != NULL)
		cq_real_del(p);
	/* Closed in time: what follows (the final .ti3) is not cut short. */
	cq_exit_close_end();
}

static void cq_guard_inst(inst *it) {
	if (!cq_json || it == NULL || it->del == cq_guarded_del)
		return;
	cq_real_del = it->del;
	it->del = cq_guarded_del;
}

/* CHROMIQ_EXT 4.3.36: a reading ended in a communication failure. The event
 * kept its two fields ("kind":"coms","detail":"") and gains: the driver's
 * own code and text, and, for an i1Pro, i1Pro 2 or i1Pro 3, which USB
 * transfer failed first and how (chromiq_usbwatch.c). Nothing is sent. */
static void cq_emit_coms_error(inst *it, int rv) {
	char usb[1600], esc[512];
	cq_usbwatch_json(usb, sizeof(usb));
	cq_json_escape(esc, sizeof(esc),
	               it != NULL && it->interp_error != NULL
	               ? it->interp_error(it, (inst_code)rv) : "");
	cq_emit_raw("{\"event\":\"error\",\"kind\":\"coms\",\"detail\":\"\","
	            "\"inst_code\":\"0x%08X\",\"driver\":\"%s\"%s}",
	            (unsigned int)rv, esc, usb);
}

/* CHROMIQ_EXT: the i1Pro 2 and i1Pro 3 indicator lights (Preferences > Beta,
 * 2026-11-13).
 *
 * Asked for with --i1pro2-lights (the flag kept its first name), and then
 * only used for a real i1Pro 2 or i1Pro 3, as the driver itself identifies it,
 * reading reflective strips or single patches by hand (never XY or chart
 * modes, so never an instrument on a table), in JSON mode, never in a replay.
 * The drivers do the rest (i1pro_imp.c / i1pro3_imp.c, CHROMIQ PATCH): lights
 * off before every measurement and at the close; between measurements the
 * i1Pro 2 shows white, the i1Pro 3 i1Profiler's recorded patterns.
 * The GUI hears {"event":"lights","active":b,"why":...,"instrument":...} once,
 * after the mode is set and before the first calibration. */
static inst *cq_lights_it = NULL;
static int cq_lights_gen = 0;	/* 2 = i1Pro 2, 3 = i1Pro 3 */
#ifdef NT
static DWORD cq_lights_thread = 0;
# define CQ_THIS_THREAD() GetCurrentThreadId()
# define CQ_SAME_THREAD(a) ((a) == GetCurrentThreadId())
#else
static pthread_t cq_lights_thread;
# define CQ_THIS_THREAD() pthread_self()
# define CQ_SAME_THREAD(a) pthread_equal((a), pthread_self())
#endif

static void cq_lights_forget(void) {
	cq_lights_service = NULL;
	cq_lights_poll = NULL;
	cq_lights_it = NULL;
}

/* The choices inside the option (the i1Pro 2 2026-11-13, the i1Pro 3 too
 * since 2026-11-14): whether this session gives result signals, i.e. whether
 * the helper owes the driver a word after every reading. The same code path
 * for both generations; only the driver entry differs. */
static int cq_lights_sig_active = 0;	/* the driver took the choice */
static int cq_lights_signals_on(void) {
	return cq_lights_it != NULL && (cq_lights_gen == 2 || cq_lights_gen == 3)
	    && cq_lights_sig_active;
}
static void cq_lights_drv_result(int good) {
	if (cq_lights_gen == 3)
		i1pro3_cq_lights_result(cq_lights_it, good);
	else
		i1pro2_cq_lights_result(cq_lights_it, good);
}
static int cq_lights_drv_owed_ms(void) {
	return cq_lights_gen == 3 ? i1pro3_cq_lights_owed_ms(cq_lights_it)
	                          : i1pro2_cq_lights_owed_ms(cq_lights_it);
}

/* The i1Pro 2 driver's sequence numbers (i1pro_imp.c CQ_LIGHTS_*). */
static const char *cq_lights_name2(int seq) {
	static const char *names[] = { "?", "white", "off_slow", "off_now",
	                               "pulse", "green2", "red2", "blue",
	                               "blue_right",	/* 4.3.53 */
	                               "red2_short" };	/* 4.3.131 */
	return seq >= 1 && seq <= 9 ? names[seq] : "?";
}

/* 4.3.52 (Preferences > Beta, under the lights; the owner, 2026-11-20): the
 * quiet time the user chose, in ms (--lights-quiet-ms, 0 to 10000); -1 = not
 * given, the driver's own 2100 ms. Only for an i1Pro 2: the i1Pro 3 has no
 * quiet time. */
static int cq_lights_quiet_ms = -1;

/* 4.3.52 (the owner, 2026-11-20: "yes build the blue light"): in an i1Pro 2
 * dual scan with result signals, i1Profiler's blue "the second pass is due",
 * sent CQ_LIGHTS_BLUE_AFTER_MS after pass 1's read_strip returned, from the
 * return pass's armed wait (the uicallback), before its button press. The
 * driver (i1pro2_cq_lights_second_pass) refuses it once the button was
 * pressed or in any other reading; a return pass begun or left before it was
 * due skips it: never sent later. Recorded: 0.53-0.67 s after pass 1's data
 * at normal speed (0.81-0.97 s in the slow steps); 550 ms is the early end,
 * which leaves the most time before the press (0.33-1.35 s after the blue in
 * i1Profiler's recordings), and the armed wait asks every 100 ms. */
#define CQ_LIGHTS_BLUE_AFTER_MS 550
static unsigned int cq_lights_blue_due = 0;	/* msec_time() the blue is due; 0 = none */

/* 4.3.130 (Preferences > Beta, OFF by default; the owner, 25 Dec 2026):
 * --lights-red-at-once. In a hand dual scan with an i1Pro 2 and result
 * signals, a first pass ArgyllCMS refused is shown in red at the blue's
 * moment, over the open ruler stream, instead of after the closing press.
 * 4.3.130 sent RED2 there: on a real i1Pro 2 the write timed out 3 of 3
 * times. Since 4.3.131 the short red (cq_i1pro2_red.h), NEVER TRIED ON AN
 * INSTRUMENT, never recorded in that place. So:
 *  - once per refused pass, never after a press or with a Stop kept;
 *  - the trigger after it waits at least the ordinary 2.1 s (RULE B),
 *    also when the user chose a shorter wait;
 *  - the misread after the closing press then sends no second red;
 *  - a failed write, or a closing read that fails or leaves the stream
 *    open, ends the session at once (readings saved): no light request
 *    and no trigger any more.
 * Without the argument nothing here runs. */
static int cq_lights_red_opt = 0;
static int cq_red_due = 0;				/* what is due at cq_lights_blue_due is the red */
static unsigned int cq_red_end = 0;		/* msec_time() when the write ended */
static int cq_red_press_ms = -1;		/* the end of the write -> the press */
static int cq_red_held_ms = 0;			/* how long triggers were held after it */
static int cq_red_user_quiet = -1;		/* the user's wait, put back after the strip */
static int cq_red_instead = 0;			/* the misread's red was shown already */

/* 4.3.53 (the owner, 2026-11-20: "make it so it does not take a day to change
 * them again"): the waits ChromIQ passes at start, in ms; -1 = not given, the
 * compiled value as before (core/instrument_waits.py holds the app's table).
 *   --lights-blue-after-ms  pass 1's end -> the blue (CQ_LIGHTS_BLUE_AFTER_MS)
 *   --lights-blue-quiet-ms  the blue -> the return pass's trigger (driver,
 *                           i1pro2_cq_lights_blue_quiet_set_ms)
 *   --lamp-off-ms           ArgyllCMS's lamp wait before a dark reading
 *                           (driver, i1pro_cq_lamp_off_ms)
 *   --lamp-off-ms-i1pro2    the same for an i1Pro 2 only (after 4.3.54; driver,
 *                           i1pro2_cq_lamp_off_ms; without it an i1Pro 2 takes
 *                           --lamp-off-ms, with neither 1100 ms)
 * A value that is not a whole number in range is not taken (said once in the
 * "waits" event) and the compiled value stays. */
static int cq_lights_blue_after_ms = -1;
static int cq_lights_blue_quiet_set_ms = -1;
static int cq_lamp_off_set_ms = -1;
static int cq_lamp_off_i1pro2_set_ms = -1;	/* after 4.3.54 */
static int cq_waits_given = 0;			/* any of the three on the command line */
static char cq_waits_ignored[160] = "";	/* the flags whose value was not taken */

/* A whole number 0..max, else -1; a refused one is noted by flag name. */
static int cq_wait_arg(const char *flag, const char *s, int max) {
	char *end = NULL;
	long v = strtol(s, &end, 10);
	cq_waits_given = 1;
	if (end != NULL && end != s && *end == '\0' && v >= 0 && v <= max)
		return (int)v;
	if (strlen(cq_waits_ignored) + strlen(flag) + 2 < sizeof(cq_waits_ignored)) {
		if (cq_waits_ignored[0] != '\0')
			strcat(cq_waits_ignored, " ");
		strcat(cq_waits_ignored, flag);
	}
	return -1;
}

static int cq_lights_blue_after_now(void) {
	return cq_lights_blue_after_ms >= 0 ? cq_lights_blue_after_ms : CQ_LIGHTS_BLUE_AFTER_MS;
}

/* The refused first pass of this strip will be shown in red at once. */
static int cq_red_wanted(int lamp_ok) {
	return cq_lights_red_opt && !lamp_ok && cq_lights_signals_on() && cq_lights_gen == 2;
}

/* A new dual strip: nothing of the last one's red is left. */
static void cq_red_new_strip(void) {
	cq_red_due = cq_red_state = cq_red_held_ms = cq_red_instead = 0;
	cq_red_press_ms = -1;
}

static void cq_lights_second_pass_due(int lamp_ok) {
	cq_lights_blue_due = 0;
	if (!cq_lights_signals_on() || cq_lights_gen != 2)
		return;
	/* 4.3.58 (item 17): after a first pass ArgyllCMS refused, no second pass
	 * is asked for (the person presses once in place to close the ruler
	 * stream, then reads pass 1 again), so the blue "second pass due" is
	 * not sent: one write fewer, nothing new on the wire. */
	if (cq_red_wanted(lamp_ok)) {	/* 4.3.130, opt-in: always 0.55 s, whatever the user chose for the blue */
		cq_red_due = 1;
		if ((cq_lights_blue_due = msec_time() + CQ_LIGHTS_BLUE_AFTER_MS) == 0)
			cq_lights_blue_due = 1;
		return;
	}
	if (!lamp_ok) {
		cq_emit_raw("{\"event\":\"lights\",\"second_pass\":\"skipped\",\"why\":\"lamp_refused\"}");
		return;
	}
	if ((cq_lights_blue_due = msec_time() + (unsigned int)cq_lights_blue_after_now()) == 0)
		cq_lights_blue_due = 1;
}

static void cq_lights_second_pass_poll(void) {
	if (cq_lights_blue_due == 0 || (int)(msec_time() - cq_lights_blue_due) < 0)
		return;
	cq_lights_blue_due = 0;
	if (!cq_lights_signals_on() || cq_lights_gen != 2)
		return;
	if (cq_dd_first_wrong) {	/* 2026-12-31: pass 1 is to be read again, no "second pass due" */
		cq_emit_raw("{\"event\":\"lights\",\"second_pass\":\"skipped\",\"why\":\"pass_one_wrong\"}");
		return;
	}
	if (cq_red_due) {
		cq_red_send();
		return;
	}
	if (!i1pro2_cq_lights_second_pass(cq_lights_it))
		cq_emit_raw("{\"event\":\"lights\",\"second_pass\":\"skipped\",\"why\":\"refused\"}");
}

static void cq_lights_second_pass_over(void) {
	if (cq_lights_blue_due != 0)
		cq_emit_raw("{\"event\":\"lights\",\"%s\":\"skipped\",\"why\":\"early\"}",
		            cq_red_due ? "red_at_once" : "second_pass");
	cq_red_due = 0;
	cq_lights_blue_due = 0;
}

/* The opt-in red goes out (4.3.130): from the armed wait, at its due time. */
static void cq_red_send(void) {
	unsigned int t0;
	int r;
	cq_red_due = 0;
	if (cq_dd_end_key != 0) {
		cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"skipped\",\"why\":\"stop\"}");
		return;
	}
	cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"start\"}");	/* said before: a hang is seen too */
	t0 = msec_time();
	r = i1pro2_cq_lights_first_pass_red(cq_lights_it);
	cq_red_end = msec_time();
	cq_red_state = r;
	if (r == 0) {
		cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"skipped\",\"why\":\"refused\"}");
		return;
	}
	/* 4.3.131: which of the two steps failed, and how long each took (-1: not
	 * begun). How many bytes were taken is not known after a time-out:
	 * icoms_usb_rw then reports 0 on every system. */
	cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"%s\",%s\"write_ms\":%d,"
	            "\"request_ms\":%d,\"data_ms\":%d}", r > 0 ? "sent" : "failed",
	            r > 0 ? "" : i1pro2_cq_lights_data_ms < 0 ? "\"failed_step\":\"request\","
	            : "\"failed_step\":\"data\",", (int)(cq_red_end - t0),
	            i1pro2_cq_lights_request_ms, i1pro2_cq_lights_data_ms);
	if (r > 0) {
		/* the closing press waits the ordinary quiet time, whatever the user
		 * chose; put back in cq_dd_strip */
		cq_red_user_quiet = i1pro2_cq_lights_quiet_ms;
		if (cq_red_user_quiet >= 0 && cq_red_user_quiet < i1pro2_cq_lights_quiet_default_ms)
			i1pro2_cq_lights_quiet_ms = -1;
	} else {
		/* the instrument may wait for the rest of the red, and the stream is
		 * open: leave the wait now, before any trigger, and end the session
		 * (cq_uicallback, cq_dd_strip) */
		cq_dd_end_key = 0x1b;
		cq_dd_end_by = cq_now_ms() - 1.0;
	}
}

static void cq_red_note_press(void) {
	if (cq_red_state > 0 && cq_red_press_ms < 0)
		cq_red_press_ms = (int)(msec_time() - cq_red_end);
}

/* The strip's wait is over and a red was sent or tried in it. The closing read
 * must have ended the ruler stream (*ended* is cq_ruler_rec's word, -1 = no
 * record). A tap too short to be a pass is an ordinary misread and closes it; a
 * time-out, a short dark read or a stream that runs on does not. Then no light
 * request goes out any more, not even the off at the close, and no trigger: the
 * session ends as after a Stop without the press, the readings saved.
 * Returns 0: go on; -1: the write failed; 1: the closing read failed or left
 * the stream open; 2: no press came after a Stop (4.3.72's own ending). */
static int cq_red_over(inst *it, const char *strip, int ended, inst_code rv, int left_open) {
	int st = cq_red_state, closed = ended == CQ_RULER_END_SHORT, net = 0;
	inst_code k = rv & inst_mask;
	cq_red_state = 0;
	if (st == 0)
		return 0;
	if (st > 0)
		i1pro2_cq_lights_quiet_ms = cq_red_user_quiet;
	if (st < 0)
		net = -1;
	else if (left_open)
		net = 2;
	else if (!closed || (cq_dd_end_key == 0 && k != inst_ok && k != inst_misread))
		net = 1;
	cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"over\",\"strip\":\"%s\","
	            "\"press_after_ms\":%d,\"held_ms\":%d,\"stream_closed\":%s,"
	            "\"rv\":\"0x%x\",\"ruler_ended\":%d,\"ends_session\":%s}", strip, cq_red_press_ms,
	            cq_red_held_ms, closed ? "true" : "false", (unsigned int)rv, ended,
	            net != 0 ? "true" : "false");
	if (net != 0) {
		cq_lights_red_opt = 0;
		if (cq_lights_it != NULL) {
			i1pro2_cq_lights_give_up(it);
			cq_lights_forget();
			cq_emit_raw("{\"event\":\"lights\",\"state\":\"unknown\"}");
		}
	} else if (cq_dd_end_key == 0)
		cq_red_instead = 1;		/* the misread that follows was shown already */
	return net;
}

/* The i1Pro 2's driver held a trigger for the quiet time after a light write
 * (RULE B, 4.3.37): one event per hold; ChromIQ says it once per session. */
static void cq_lights_held2(int ms) {
	if (cq_red_state > 0)
		cq_red_held_ms += ms;		/* 4.3.130 */
	/* 4.3.52 fix round: a hold after the dual scan's blue counts from the
	 * blue's own quiet time (i1pro2_cq_lights_blue_quiet_ms), not the user's */
	if (i1pro2_cq_lights_held_after_blue)
		cq_emit_raw("{\"event\":\"lights\",\"held_ms\":%d,\"after\":\"blue\","
		            "\"quiet_ms\":%d}", ms, cq_lights_blue_quiet_set_ms >= 0
		            ? cq_lights_blue_quiet_set_ms : i1pro2_cq_lights_blue_quiet_ms);
	else
		cq_emit_raw("{\"event\":\"lights\",\"held_ms\":%d}", ms);
}

/* A sequence the i1Pro 2's driver sent: one line for ChromIQ's log. */
static void cq_lights_sent2(int seq) {
	cq_usbwatch_light(cq_lights_name2(seq));	/* 4.3.36: for an error event */
	if (seq == 7 || seq == 8)	/* 4.3.53: which side, and from what ruler count */
		cq_emit_raw("{\"event\":\"lights\",\"sent\":\"%s\",\"side\":\"%s\","
		            "\"ruler_net\":%ld,\"direction_known\":%s}", cq_lights_name2(seq),
		            seq == 8 ? "right" : "left", i1pro2_cq_lights_blue_net,
		            i1pro2_cq_lights_blue_known ? "true" : "false");
	else
		cq_emit_raw("{\"event\":\"lights\",\"sent\":\"%s\"}",
		            cq_lights_name2(seq));
}

/* A pattern the i1Pro 3's driver sent (never its off). With result signals
 * green and red are ChromIQ's verdict and get the i1Pro 2's names, so the
 * Measure log says them in the same words; otherwise they are the driver's
 * own (did the instrument take a reading) and only go to the app log. */
static void cq_lights_sent3(int seq) {
	const char *name = "?";
	if (seq == 1)
		name = "ready";
	else if (seq == 2)
		name = cq_lights_sig_active ? "green2" : "instrument_green2";
	else if (seq == 3)
		name = cq_lights_sig_active ? "red2" : "instrument_red2";
	cq_usbwatch_light(name);	/* 4.3.36: for an error event */
	cq_emit_raw("{\"event\":\"lights\",\"sent\":\"%s\"}", name);
}

/* The number of the strip whose result is owed ({"event":"lights_owed"}). */
static int cq_lights_seq = 0;

/* Green twice (good 1), red twice (0), or the ready light if dark (-1), when
 * this session gives result signals. Only ever called on this thread with no
 * driver call in progress: after read_strip / read_sample returned, or from
 * cq_lights_poll_fn. */
static void cq_lights_say(int good) {
	int shown = cq_red_instead;
	cq_red_instead = 0;
	if (!cq_lights_signals_on())
		return;
	if (shown && good == 0) {	/* 4.3.130: this refusal was shown before the press */
		cq_emit_raw("{\"event\":\"lights\",\"red_at_once\":\"no_second_red\"}");
		return;
	}
	cq_lights_drv_result(good);
}

/* An accepted strip has been reported: its result is ChromIQ's to give. */
static void cq_lights_owe_strip(void) {
	if (!cq_lights_signals_on())
		return;
	cq_lights_seq++;
	cq_lights_drop_verdict();	/* anything stored is for an earlier strip */
	if (cq_lights_gen == 3)
		i1pro3_cq_lights_owe(cq_lights_it);
	else
		i1pro2_cq_lights_owe(cq_lights_it);
	cq_emit_raw("{\"event\":\"lights_owed\",\"n\":%d}", cq_lights_seq);
}

/* Before the next strip or patch is waited for: the ready light, if dark
 * and no result is owed (a calibration, a command or a failed transfer may
 * have left them dark). */
static void cq_lights_prompt(void) {
	if (!cq_lights_signals_on() || cq_lights_drv_owed_ms() >= 0)
		return;
	cq_lights_drv_result(-1);
	/* 4.3.149 (issue 228): the opt-in red at once ends dark, unlike RED2 */
	if (cq_lights_gen == 2)
		i1pro2_cq_lights_ready_after_red(cq_lights_it);
}

/* Where the instrument is idle (cq_lights_poll): ChromIQ's verdict on the
 * owed strip, if it is for that strip; without one after 3 s, the ready
 * light. A verdict for any other strip, or when none is owed, is dropped. */
#define CQ_LIGHTS_VERDICT_WAIT_MS 3000
static void cq_lights_poll_fn(void) {
	int owed, v, n;
	if (!cq_lights_signals_on())
		return;
	/* Read and cleared at once: a verdict the reader thread stores in
	 * between is kept for the next poll, never wiped. */
	v = cq_lights_take_verdict(&n);
	owed = cq_lights_drv_owed_ms();
	if (owed < 0)
		return;
	if (v != 0 && n == cq_lights_seq)
		cq_lights_say(v == 1);
	else if (owed >= CQ_LIGHTS_VERDICT_WAIT_MS)
		cq_lights_say(-1);
}

/* The lights go off on the main thread (cq_cmd_take_key, see chromiq_ext.h),
 * on the way out through exit() (an error() after the session began), and in
 * the close itself (i1pro_imp.c del_i1proimp). */
static void cq_lights_do_off(void) {
	inst *it = cq_lights_it;
	int off = 1;
	if (it == NULL)
		return;
	cq_lights_forget();
	if (cq_lights_gen == 3)
		off = i1pro3_cq_lights_end(it);
	else
		off = i1pro2_cq_lights_end(it);
	/* Both say whether their lights are known to be off: when a trigger was
	 * still pending or the off failed they may still play. The i1Pro 2 keeps
	 * its "lights may still be on" marker for the next Start then. */
	if (off)
		cq_emit_raw("{\"event\":\"lights\",\"state\":\"off\"}");
	else
		cq_emit_raw("{\"event\":\"lights\",\"state\":\"unknown\"}");
}

static void cq_lights_atexit(void) {
	/* Only from the thread that drives the instrument, never from a signal
	 * handler's exit, and never once the instrument is being closed. */
	if (cq_lights_it == NULL || cq_exiting_on_signal
	 || !CQ_SAME_THREAD(cq_lights_thread))
		return;
	/* If the off cannot complete (a stuck transfer, a lock never released),
	 * the exit guard ends the process; with the deadline a closed instrument
	 * gets for the rest of the exit (30 s), so an ordinary exit keeps its
	 * own exit code. */
	cq_exit_deadline_arm(CQ_EXIT_AFTER_CLOSE_MS);
	cq_lights_do_off();
}

/* The driver says a light request failed; it has given the lights up, and
 * they may stay as they were (an off may not have arrived). Since 4.3.36 the
 * event names the program (before, every one but white was "off"). */
static void cq_lights_failed(int seq, int icom_err) {
	cq_lights_forget();
	cq_emit_raw("{\"event\":\"lights\",\"state\":\"failed\",\"step\":\"%s\","
	            "\"err\":%d}", cq_lights_name2(seq), icom_err);
}

/* The i1Pro 3's: seq 1-3 are its patterns, 4 its off (named since 4.3.36,
 * as the i1Pro 2's are: before, every one but the off was "pattern"). */
static void cq_lights_failed3(int seq, int icom_err) {
	static const char *names[] = { "?", "ready", "green2", "red2", "off" };
	cq_lights_forget();
	cq_emit_raw("{\"event\":\"lights\",\"state\":\"failed\",\"step\":\"%s\","
	            "\"err\":%d}", seq >= 1 && seq <= 4 ? names[seq] : "?", icom_err);
}

static void cq_lights_for_session(inst *it, int rmode, int emis, int trans,
                                  int displ) {
	const char *why = NULL;
	int choices = 0;
	if (!cq_i1pro2_lights || !cq_json)
		return;
	if (it == NULL || cq_replay_active()
	 || (it->dtype != instI1Pro2 && it->dtype != instI1Pro3))
		why = "instrument";
	else if (emis || trans || displ || (rmode != 0 && rmode != 1))
		why = "mode";
	else {
		static int registered = 0;
		cq_lights_gen = it->dtype == instI1Pro3 ? 3 : 2;
		/* The two choices, for both generations since 2026-11-14, as asked
		 * (4.3.36's pause of the i1Pro 2's, cq_beta_pause.h, ended with
		 * 4.3.37's rebuilt order and is gone since 4.3.38). */
		if (cq_lights_gen == 2) {
			i1pro2_cq_lights_options(it, cq_lights_signals, cq_lights_left_on);
			i1pro2_cq_lights_quiet_ms = cq_lights_quiet_ms;	/* 4.3.52; -1 = 2100 ms */
			i1pro2_cq_lights_blue_quiet_set_ms = cq_lights_blue_quiet_set_ms;	/* 4.3.53; -1 = 370 ms */
			i1pro2_cq_lights_sent = cq_lights_sent2;
			i1pro2_cq_lights_held = cq_lights_held2;
			i1pro2_cq_lights_hold_poll = cq_lights_take_pending;	/* 4.3.37 M3 */
		} else {
			i1pro3_cq_lights_options(it, cq_lights_signals, cq_lights_left_on);
			i1pro3_cq_lights_sent = cq_lights_sent3;
		}
		i1pro2_cq_lights_note = cq_lights_failed;
		i1pro3_cq_lights_note = cq_lights_failed3;
		cq_lights_thread = CQ_THIS_THREAD();
		cq_lights_it = it;
		cq_lights_service = cq_lights_do_off;
		if (!registered) {
			registered = 1;
			atexit(cq_lights_atexit);
		}
		if (!(cq_lights_gen == 3 ? i1pro3_cq_lights_begin(it)
		                         : i1pro2_cq_lights_begin(it))) {
			cq_lights_forget();
			why = "lights";
		} else {
			/* What the driver took (both choices, on any i1Pro 2 or 3). */
			choices = cq_lights_gen == 3 ? i1pro3_cq_lights_choices(it)
			                             : i1pro2_cq_lights_choices(it);
			cq_lights_sig_active = (choices & 1) != 0;
			if (cq_lights_sig_active)
				cq_lights_poll = cq_lights_poll_fn;
		}
	}
	if (why == NULL)
		cq_emit_raw("{\"event\":\"lights\",\"active\":true,"
		            "\"instrument\":\"%s\",\"signals\":%s,"
		            "\"during_reading\":\"%s\",\"firmware\":%d,\"quiet_ms\":%d,"
		            "\"blue_quiet_ms\":%d}",
		            cq_lights_gen == 3 ? "i1pro3" : "i1pro2",
		            choices & 1 ? "true" : "false",
		            choices & 2 ? "on" : "off",
		            cq_lights_gen == 3 ? i1pro3_cq_lights_firmware(it)
		                               : i1pro2_cq_lights_firmware(it),
		            /* 4.3.52: the quiet time in use (-1: none, an i1Pro 3), and
		             * the dual scan's blue's own (fix round); both numbers are
		             * the driver's, written there once */
		            cq_lights_gen == 3 ? -1
		            : cq_lights_quiet_ms >= 0 ? cq_lights_quiet_ms
		            : i1pro2_cq_lights_quiet_default_ms,
		            cq_lights_gen == 3 ? -1
		            : cq_lights_blue_quiet_set_ms >= 0 ? cq_lights_blue_quiet_set_ms
		            : i1pro2_cq_lights_blue_quiet_ms);
	else
		cq_emit_raw("{\"event\":\"lights\",\"active\":false,\"why\":\"%s\"}",
		            why);
}

/* CHROMIQ_EXT: the ruler check (Preferences > Beta, 2026-11-14; stage 1, CHECK
 * ONLY). Asked for with --ruler, and then used only for a real i1Pro 2 (whose
 * EEPROM reports the ruler sensor) or i1Pro 3, as the driver itself identifies
 * it, reading reflective STRIPS by hand, in JSON mode; in a replay only when
 * CHROMIQ_REPLAY_INSTRUMENT names an i1Pro 2 or 3. Around each read_strip the
 * driver is armed for that one strip; afterwards its record goes to the GUI as
 * ONE {"event":"ruler_strip",...} line, before anything else is said about
 * the strip. Nothing here touches a reading: the record is a copy. Once per
 * session: {"event":"ruler","active":b,"instrument":...,"firmware":n,...}. */
#include "cq_ruler.h"
static inst *cq_ruler_it = NULL;
static int cq_ruler_gen = 0;		/* 2 = i1Pro 2, 3 = i1Pro 3 */
static int cq_ruler_replay = 0;
/* The margin tolerance (Beta, 2026-11-16, --margin-tolerance): in use only
 * with the ruler check on a real i1Pro 2 (or its replay). */
static int cq_margin_active = 0;

static void cq_ruler_for_session(inst *it, int rmode, int emis, int trans,
                                 int displ) {
	const char *why = NULL;
	int fw = -1, sensor = 0;
	if (!cq_ruler || !cq_json)
		return;
	cq_ruler_it = NULL;
	cq_ruler_gen = 0;
	cq_ruler_replay = 0;
	cq_margin_active = 0;
	if (it == NULL)
		why = "instrument";
	else if (emis || trans || displ || rmode != 1)
		why = "mode";
	else if (cq_replay_active()) {
		cq_ruler_gen = cq_replay_ruler_gen();
		if (cq_ruler_gen == 0)
			why = "instrument";
		else {
			cq_ruler_replay = 1;
			fw = cq_ruler_gen == 2 ? 634 : 105;
			sensor = 1;
		}
	} else if (it->dtype == instI1Pro2) {
		/* 4.3.38: back as 4.3.35 shipped it (4.3.36 and 4.3.37 paused it). */
		cq_ruler_gen = 2;
		fw = i1pro2_cq_ruler_firmware(it);
		sensor = i1pro2_cq_ruler_options(it, 1);
		if (!sensor)
			why = "sensor";
	} else if (it->dtype == instI1Pro3) {
		cq_ruler_gen = 3;
		fw = i1pro3_cq_ruler_firmware(it);
		sensor = i1pro3_cq_ruler_sensor(it);
		if (!i1pro3_cq_ruler_options(it, 1))
			why = "instrument";
	} else
		why = "instrument";
	if (why == NULL)
		cq_ruler_it = it;
	/* the margin tolerance: an additive field, only when it was asked for */
	{
		const char *mt = "";
		if (cq_margin) {
			if (why != NULL)
				mt = ",\"margin_tolerance\":\"no_ruler\"";
			else if (cq_ruler_gen != 2)
				mt = ",\"margin_tolerance\":\"not_i1pro2\"";
			else if (cq_ruler_replay ? cq_replay_margin_ok()
			                         : i1pro2_cq_tol_options(it, 1)) {
				cq_margin_active = 1;
				mt = ",\"margin_tolerance\":\"on\"";
			} else
				mt = ",\"margin_tolerance\":\"off\"";
		}
		if (why == NULL)
			cq_emit_raw("{\"event\":\"ruler\",\"active\":true,\"instrument\":\"%s\","
			            "\"firmware\":%d,\"sensor\":%s,\"argyll\":\"%s\"%s}",
			            cq_ruler_gen == 3 ? "i1pro3" : "i1pro2", fw,
			            sensor ? "true" : "false", ARGYLL_VERSION_STR, mt);
		else
			cq_emit_raw("{\"event\":\"ruler\",\"active\":false,\"why\":\"%s\"%s%s%s%s}",
			            why, cq_ruler_gen ? ",\"instrument\":\"" : "",
			            cq_ruler_gen == 3 ? "i1pro3" : cq_ruler_gen == 2 ? "i1pro2" : "",
			            cq_ruler_gen ? "\"" : "", mt);
	}
}

/* Around one read_strip (both no-ops when the ruler is not in use). */
static void cq_ruler_arm(int on) {
	if (cq_ruler_it == NULL)
		return;
	if (cq_ruler_replay)
		return;
	if (cq_ruler_gen == 3)
		i1pro3_cq_ruler_arm(cq_ruler_it, on);
	else
		i1pro2_cq_ruler_arm(cq_ruler_it, on);
}

static const char *cq_ruler_end_name(int e) {
	switch (e) {
	case CQ_RULER_END_SHORT:     return "short";
	case CQ_RULER_END_CANCELLED: return "cancelled";
	case CQ_RULER_END_TIMEOUT:   return "timeout";
	case CQ_RULER_END_ERROR:     return "error";
	case CQ_RULER_END_NOSTART:   return "not_started";
	case CQ_RULER_END_ARGYLL:    return "argyll";
	case CQ_RULER_END_RUNNING:   return "running";
	default:                     return "none";
	}
}

static const char *cq_ruler_giveup_name(int g) {
	static const char *n[] = { "none", "error", "no_data", "stream_did_not_end",
	                           "measurement_failed", "rate", "not_started",
	                           "timeout" };
	return g >= 0 && g <= 7 ? n[g] : "other";
}

/* The margin tolerance (Preferences > Beta, 2026-11-16). What read_strips
 * hands over for the strip just read (set right before cq_ruler_after_strip). */
#include "chromiq_margin.h"
static struct {
	ipatch *vals;		/* the read_strip result buffer */
	int nvals;			/* patches asked of read_strip */
	chcol **scols;		/* the chart, row by row */
	int stipa, totpa, npat, oroi;
	int padded;			/* skipp / nextrap: a DTP41-style strip */
} cq_mctx;

static void cq_margin_set(ipatch *vals, int nvals, chcol **scols, int stipa,
                          int totpa, int npat, int oroi, int padded) {
	cq_mctx.vals = vals;
	cq_mctx.nvals = nvals;
	cq_mctx.scols = scols;
	cq_mctx.stipa = stipa;
	cq_mctx.totpa = totpa;
	cq_mctx.npat = npat;
	cq_mctx.oroi = oroi;
	cq_mctx.padded = padded;
}

/* The ruler position (signed steps) at each candidate's first and last
 * reading: reading index = sample index / clocks, as the ruler file does. */
static double cq_margin_pos_at(const cq_ruler_rec *r, double rd) {
	static const int order[4] = { 0, 1, 3, 2 };	/* code -> quadrature step */
	long at = 0;
	int i, prev = r->first & 3, cum = 0;
	double clocks = r->clocks > 0 ? (double)r->clocks : 136.0;
	for (i = 0; i < r->nch; i++) {
		int c = r->ch_code[i] & 3, d;
		at += r->ch_gap[i];
		if ((double)at / clocks > rd)
			break;
		d = (order[c] - order[prev] + 4) % 4;
		cum += d == 1 ? 1 : d == 3 ? -1 : 0;
		prev = c;
	}
	return (double)cum;
}

/* The whole recording's net travel (last ruler position minus first) and the
 * most the position fell back against that direction, over every ruler step
 * (the margin tolerance's rule 0a: a reading that moved backwards is never
 * rescued). Same step counting as cq_margin_pos_at. */
static void cq_margin_motion(const cq_ruler_rec *r, double *net, double *back,
                             int *skipped) {
	static const int order[4] = { 0, 1, 3, 2 };
	int i, prev = r->first & 3, cum = 0, hi = 0, lo = 0;
	int bpos = 0, bneg = 0;		/* fall-back while moving up / down */
	*skipped = 0;
	for (i = 0; i < r->nch; i++) {
		int c = r->ch_code[i] & 3, d = (order[c] - order[prev] + 4) % 4;
		cum += d == 1 ? 1 : d == 3 ? -1 : 0;
		if (d == 2)
			(*skipped)++;	/* two positions at once: direction unknown */
		prev = c;
		if (cum > hi)
			hi = cum;
		if (cum < lo)
			lo = cum;
		if (hi - cum > bpos)
			bpos = hi - cum;
		if (cum - lo > bneg)
			bneg = cum - lo;
	}
	*net = (double)cum;
	*back = (double)(cum >= 0 ? bpos : bneg);
}

/* ArgyllCMS refused this reading: try rules M and L. On a rescue the
 * candidates' values (computed by the driver exactly as patches) replace the
 * result, the record's cut says where they are, and *rv becomes inst_ok, so
 * every check after this sees an ordinary reading. js gets the additive
 * "margin" field of the ruler_strip event. */
static void cq_margin_try(cq_ruler_rec *r, inst_code *rv, const char *reason,
                          char *js, size_t jsz) {
	static cqm_cands c;
	cqm_result res;
	cqm_chart ch;
	double *lab = NULL;
	const ipatch *cv = (const ipatch *)r->cand_vals;
	int i, j, why, rows, N = cq_mctx.stipa;
	char esc[160], rsn[160];
	js[0] = '\0';
	cq_json_escape(rsn, sizeof(rsn), reason != NULL ? reason : "");
	why = r->cand_why == 0x3B ? CQM_WHY_NOTENOUGH	/* I1PRO_RD_NOTENOUGHPATCHES */
	    : r->cand_why == 0x3C ? CQM_WHY_TOOMANY		/* I1PRO_RD_TOOMANYPATCHES */
	    : r->cand_why == 0x42 ? CQM_WHY_LEADTRAIL	/* I1PRO_RD_LEADTRAILINCONS */
	    : 0;
	memset(&res, 0, sizeof(res));
	if (why == 0 || cv == NULL || r->ncand < 3)
		snprintf(res.why, sizeof(res.why), "no candidates");
	else if (cq_mctx.vals == NULL || cq_mctx.scols == NULL || cq_mctx.padded
	      || cq_mctx.nvals != N || N < 4 || cq_mctx.oroi < 0)
		snprintf(res.why, sizeof(res.why), "this strip layout is not covered");
	else if (r->ch_gap == NULL || r->nch < 10 || r->ended != CQ_RULER_END_SHORT
	      || r->stream_did_not_end || r->ch_dropped != 0)
		snprintf(res.why, sizeof(res.why), "no complete ruler record");
	else {
		rows = cq_mctx.npat / N;
		if (rows > cq_mctx.totpa)
			rows = cq_mctx.totpa;
		if (cq_mctx.oroi >= rows
		 || (lab = (double *)malloc(sizeof(double) * 3 * rows * N)) == NULL)
			snprintf(res.why, sizeof(res.why), "this strip layout is not covered");
		else {
			for (i = 0; i < rows * N; i++)
				cqm_xyz2lab(cq_mctx.scols[i]->eXYZ, lab + 3 * i);
			c.n = r->ncand < CQM_MAXC ? r->ncand : CQM_MAXC;
			cq_margin_motion(r, &c.net, &c.back, &c.skipped);
			for (i = 0; i < c.n; i++) {
				double a, b, e = (double)(r->cand_ss[i] + r->cand_no[i] - 1);
				c.ss[i] = r->cand_ss[i];
				c.no[i] = r->cand_no[i];
				c.flags[i] = r->cand_flags[i];
				if (!cv[i].XYZ_v)
					c.flags[i] |= CQM_F_SPARSE;
				cqm_xyz2lab(cv[i].XYZ, c.lab[i]);
				if (r->readings > 0 && e > r->readings - 1)
					e = r->readings - 1;
				a = cq_margin_pos_at(r, (double)r->cand_ss[i]);
				b = cq_margin_pos_at(r, e);
				c.p0[i] = a;
				c.steps[i] = b - a;	/* SIGNED: a pass backwards is not a patch
									 * (review 2026-11-16, BLOCKER-1) */
			}
			ch.rows = rows;
			ch.npatch = N;
			ch.lab = lab;
			ch.exp = cq_mctx.oroi;
			cqm_decide(&c, &ch, why, &res);
		}
	}
	if (res.accept) {
		/* 2026-11-16d, additive: the numbers the rule used, for the ruler
		 * diagnostics file (each kept patch's ruler travel and readings, the
		 * accounting of rule 0b, the ratios of rules 6 and 7) */
		char kst[1200], kno[600];
		size_t ko = 0, kn = 0;
		kst[0] = kno[0] = '\0';
		for (i = 0; i < N; i++) {
			int k = res.sel[i];
			if (ko < sizeof(kst))
				ko += snprintf(kst + ko, sizeof(kst) - ko, "%s%.0f", i ? "," : "",
				               (c.net >= 0.0 ? 1.0 : -1.0) * c.steps[k]);
			if (kn < sizeof(kno))
				kn += snprintf(kno + kn, sizeof(kno) - kn, "%s%d", i ? "," : "", c.no[k]);
		}
		if (ko >= sizeof(kst) || kn >= sizeof(kno))
			kst[0] = kno[0] = '\0';	/* never a cut-off list */
		for (i = 0; i < N; i++) {
			int k = res.sel[i], nnn = (c.no[k] * 2) / 3;
			cq_mctx.vals[i] = cv[k];
			cq_ruler_rec_cut(r, i, c.ss[k] + (c.no[k] - nnn + 1) / 2, nnn, 0);
		}
		r->ncut = N;
		*rv = inst_ok;
		snprintf(js, jsz, ",\"margin\":{\"tried\":true,\"accepted\":true,"
		         "\"rule\":\"%c\",\"left_start\":%d,\"left_end\":%d,"
		         "\"standing\":%d,\"leader\":%s,\"fit\":%.2f,\"rival\":%.2f,"
		         "\"segments\":%d,\"back\":%.0f,\"refused_because\":\"%s\","
		         "\"rules\":\"%s\","
		         "\"travel\":{\"net\":%.0f,\"back\":%.0f,\"back_limit\":%.0f,"
		         "\"median_segment\":%.1f,\"pitch\":%.2f,\"span\":%.1f,"
		         "\"largest_step\":%.3f,\"largest_step_limit\":%.2f,"
		         "\"kept_steps\":[%s],\"kept_readings\":[%s]},"
		         "\"ratios\":{\"fit_to_rival\":%.3f,\"halves_worst\":%.3f,"
		         "\"limit\":%.2f,\"fit_limit\":%.0f}}",
		         res.rule, res.left_start, res.left_end, res.standing,
		         res.leader ? "true" : "false", res.fit, res.rival, r->ncand,
		         c.back, rsn, cqm_version(),
		         c.net, c.back, CQM_BACK_TOL, res.med, res.pitch, res.span,
		         res.big_step, CQM_ACCOUNT, kst, kno,
		         res.rival > 0.0 ? res.fit / res.rival : -1.0, res.half_worst,
		         CQM_RATIO, CQM_GOOD);
	} else {
		cq_json_escape(esc, sizeof(esc), res.why);
		snprintf(js, jsz, ",\"margin\":{\"tried\":true,\"accepted\":false,"
		         "\"why\":\"%s\",\"segments\":%d,\"back\":%.0f,\"rules\":\"%s\"}",
		         esc, r->ncand, c.back, cqm_version());
	}
	free(lab);
	(void)j;
}

/* After read_strip, whatever it returned: the record, if the driver made one
 * for this strip. One line, written whole (cq_out_lock); numbers only. With
 * the margin tolerance in use, a reading ArgyllCMS refused may be rescued
 * here (*rv becomes inst_ok); without it *rv is never touched. */
static int cq_ruler_said = 0;	/* 4.3.148: this strip's ruler record went out */
static void cq_ruler_after_strip(const char *label, inst_code *prv) {
	cq_ruler_rec r;
	char esc[64], reason[256], mjs[4096];
	int i, got, state, rv = (int)*prv;
	if (cq_ruler_it == NULL)
		return;
	if (cq_ruler_replay)
		got = cq_replay_ruler_take(&r);
	else if (cq_ruler_gen == 3)
		got = i1pro3_cq_ruler_take(cq_ruler_it, &r);
	else
		got = i1pro2_cq_ruler_take(cq_ruler_it, &r);
	cq_ruler_arm(0);
	if (!got)
		return;
	cq_ruler_said = 1;
	state = cq_ruler_replay ? r.giveup
	      : cq_ruler_gen == 3 ? i1pro3_cq_ruler_state(cq_ruler_it)
	                          : i1pro2_cq_ruler_state(cq_ruler_it);
	if (!cq_ruler_replay && cq_ruler_gen == 2) {
		int tw = i1pro2_cq_trigger_wait_ms(cq_ruler_it);	/* 2026-11-16, additive */
		r.trigger_wait_ms = tw > 0 ? tw : 0;
	}
	cq_json_escape(esc, sizeof(esc), label != NULL ? label : "");
	/* 4.3.37: why a strip that was not read was refused (the driver's own
	 * words, e.g. "Not enough patches"), for the diagnostics file: the most
	 * useful case for the ruler work. "" for a strip that was read. */
	reason[0] = '\0';
	if (rv != inst_ok && cq_ruler_it->interp_error != NULL)
		cq_json_escape(reason, sizeof(reason),
		               cq_ruler_it->interp_error(cq_ruler_it, (inst_code)rv));
	mjs[0] = '\0';
	if (cq_margin_active && (rv & inst_mask) == inst_misread && r.ncand > 0) {
		cq_margin_try(&r, prv, cq_ruler_it->interp_error != NULL
		              ? cq_ruler_it->interp_error(cq_ruler_it, (inst_code)rv) : "",
		              mjs, sizeof(mjs));
		if (*prv == inst_ok) {
			rv = inst_ok;
			reason[0] = '\0';	/* the strip was read; why it was refused is in "margin" */
		}
	}
	cq_out_lock();
	fprintf(stdout, "\n{\"event\":\"ruler_strip\",\"strip\":\"%s\","
	        "\"reason\":\"%s\","
	        "\"instrument\":\"%s\",\"result\":\"%s\",\"ended\":\"%s\","
	        "\"icom_err\":%d,\"samples\":%ld,\"bytes\":%ld,\"readings\":%d,"
	        "\"clocks\":%d,\"clock_s\":%.9g,\"inttime\":%.9g,\"first\":%d,"
	        "\"changes_dropped\":%ld,\"argyll_used\":%s,\"npos\":%d,"
	        "\"giveup\":\"%s\",\"given_up\":%s,\"stream_did_not_end\":%s,"
	        "\"rate_ms\":%d,\"trigger_wait_ms\":%d%s,\"changes\":[",
	        esc, reason, cq_ruler_gen == 3 ? "i1pro3" : "i1pro2",
	        rv == inst_ok ? "read" : (rv & inst_mask) == inst_misread
	            ? "misread" : "other",
	        cq_ruler_end_name(r.ended), r.icom_err, r.samples, r.bytes,
	        r.readings, r.clocks, r.clock_s, r.inttime, r.first,
	        r.ch_dropped, r.argyll_used ? "true" : "false", r.npos,
	        cq_ruler_giveup_name(r.giveup), state > 0 ? "true" : "false",
	        r.stream_did_not_end ? "true" : "false", r.rate_ms,
	        r.trigger_wait_ms, mjs);
	for (i = 0; i < r.nch && r.ch_gap != NULL; i++)
		fprintf(stdout, "%s%d,%d", i ? "," : "", r.ch_gap[i], r.ch_code[i]);
	fprintf(stdout, "],\"cut_domain\":%d,\"cut\":[", r.cut_domain);
	for (i = 0; i < r.ncut; i++)
		fprintf(stdout, "%s%d,%d", i ? "," : "", r.cut_ss[i], r.cut_no[i]);
	fprintf(stdout, "],\"trace_domain\":%d,\"trace_step\":%d,\"trace\":[",
	        r.trace_domain, r.trace_step);
	for (i = 0; i < r.ntrace * 3 && r.trace != NULL; i++)
		fprintf(stdout, "%s%u", i ? "," : "", (unsigned)r.trace[i]);
	fprintf(stdout, "]");
	cq_ruler_rec_print_recogniser(stdout, &r);	/* 4.3.148 */
	fprintf(stdout, "}\n");
	fflush(stdout);
	cq_out_unlock();
	cq_ruler_rec_clear(&r);
}

/* ---- 4.3.148 (issue 230): THE LIGHT OF A REFUSED STRIP, FOR ANY INSTRUMENT ----
 * One event "strip_light" for every strip read by hand that the instrument's
 * driver refused after it had looked for the patches, and for the first
 * accepted one of the session to compare with: the fields of "ruler_strip"
 * that have nothing to do with a ruler, under the same names ("trace", "cut",
 * "readings", "recogniser", "reason", ...), and "ruler": false. Nothing when
 * the strip's ruler record already said it (ruler_strip, dual_trace).
 * Like the dual scan's (chromiq_dualdev.c) it is only put aside here and
 * written by a thread of its own once the strip's events are out and the
 * helper waits for the person. Nothing is sent and nothing waits for it. */
#include "chromiq_striplight.h"

typedef struct {
	cq_ruler_rec r;			/* owned */
	char strip[64], reason[256];	/* escaped */
	const char *inst;
	int read;
} cq_sl_line;

static cq_sl_line *cq_sl = NULL;	/* waits to be written */
static athread *cq_sl_th = NULL;
static int cq_sl_compared = 0;		/* the accepted one is out */

static void cq_sl_free(cq_sl_line *g) {
	if (g != NULL) {
		cq_ruler_rec_clear(&g->r);
		free(g);
	}
}

static int cq_sl_write(void *pp) {
	cq_sl_line *g = (cq_sl_line *)pp;
	const cq_ruler_rec *r = &g->r;
	int i;
	cq_out_lock();
	fprintf(stdout, "\n{\"event\":\"strip_light\",\"strip\":\"%s\",\"reason\":\"%s\","
	        "\"instrument\":\"%s\",\"result\":\"%s\",\"ruler\":false,\"readings\":%d",
	        g->strip, g->reason, g->inst, g->read ? "read" : "misread", r->readings);
	if (r->inttime > 0.0)
		fprintf(stdout, ",\"inttime\":%.9g", r->inttime);
	cq_ruler_rec_print_recogniser(stdout, r);
	fprintf(stdout, ",\"cut_domain\":%d,\"cut\":[", r->cut_domain);
	for (i = 0; i < r->ncut; i++)
		fprintf(stdout, "%s%d,%d", i ? "," : "", r->cut_ss[i], r->cut_no[i]);
	fprintf(stdout, "],\"trace_domain\":%d,\"trace_step\":%d,\"trace\":[",
	        r->trace_domain, r->trace_step);
	for (i = 0; i < r->ntrace * 3 && r->trace != NULL; i++)
		fprintf(stdout, "%s%u", i ? "," : "", (unsigned)r->trace[i]);
	fprintf(stdout, "]}\n");
	fflush(stdout);
	cq_out_unlock();
	cq_sl_free(g);
	return 0;
}

static void cq_sl_join(void) {
	if (cq_sl_th == NULL)
		return;
	cq_sl_th->wait(cq_sl_th);
	cq_sl_th->del(cq_sl_th);
	cq_sl_th = NULL;
}

static void cq_strip_light_drop(void) {
	cq_sl_free(cq_sl);
	cq_sl = NULL;
}

static void cq_strip_light_flush(void) {
	cq_sl_line *g = cq_sl;
	if (g == NULL)
		return;
	cq_sl = NULL;
	cq_sl_join();			/* the strip before: long done */
	if ((cq_sl_th = new_athread(cq_sl_write, (void *)g)) == NULL)
		cq_sl_write((void *)g);
}

static void cq_sl_atexit(void) {
	cq_sl_line *g = cq_sl;
	if (cq_exiting_on_signal)
		return;
	cq_sl_join();
	cq_sl = NULL;
	if (g != NULL)
		cq_sl_write((void *)g);
}

/* After the strip: *lrv* what its read_strip said, *rv* what became of it. */
static void cq_strip_light_keep(inst *it, const char *label, inst_code lrv, inst_code rv) {
	static int registered = 0;
	cq_sl_line *g;
	cq_ruler_rec r;
	if (!cq_strip_light_take(&r))
		return;
	if (cq_ruler_said || cq_dd_rl != NULL		/* the ruler's record has it all */
	 || (rv & inst_mask) == inst_user_abort
	 || (lrv == inst_ok && (rv != inst_ok || cq_sl_compared))
	 || (g = (cq_sl_line *)calloc(1, sizeof(cq_sl_line))) == NULL) {
		cq_ruler_rec_clear(&r);
		return;
	}
	g->r = r;
	g->read = lrv == inst_ok;
	if (g->read)
		cq_sl_compared = 1;
	cq_json_escape(g->strip, sizeof(g->strip), label != NULL ? label : "");
	if (!g->read && it->interp_error != NULL)
		cq_json_escape(g->reason, sizeof(g->reason), it->interp_error(it, lrv));
	g->inst = it->dtype == instI1Pro ? "i1pro" : it->dtype == instI1Pro2 ? "i1pro2"
	        : it->dtype == instI1Pro3 ? "i1pro3" : it->dtype == instColorMunki ? "colormunki" : "";
	if (!registered) {
		registered = 1;
		atexit(cq_sl_atexit);
	}
	cq_sl_free(cq_sl);
	cq_sl = g;
}

/* A scan that took longer than this from its trigger to its end was a real
 * attempt at a strip, however it failed, and is never part of a gesture. A
 * quick tap ends in about 0.2-0.3 s on a ColorMunki (Basti's hand test,
 * 2026-10-25). The press-to-press wait (at most 1.5 s) is the other guard: a
 * second press always comes after the first one was let go, so a group can
 * only begin with a press that was held for less than the wait. */
#define CQ_GESTURE_MAX_SCAN_MS 2000.0

/* A gesture was made at the strip or patch *label*: say so, and wait for the
 * GUI to act on it, in the same hold as {"cmd":"hold"} (switch gate open, so
 * a press is only reported, never a trigger). Returns what cq_hold_wait
 * returns; a goto's label is copied into *glab*. Nothing was read and
 * nothing is written: the reading the gesture's own taps made is dropped by
 * the caller before this. */
static int cq_gesture_hold(const char *unit, const char *label, int n,
                           const int *gaps, char *glab, size_t glablen) {
	char js[160];
	char esc[64];
	int hk;
	cq_strip_light_drop();		/* 4.3.148: the taps of a gesture are no refused strip */
	cq_press_group_json(js, sizeof(js), n, gaps);
	cq_json_escape(esc, sizeof(esc), label != NULL ? label : "");
	cq_emit_raw("{\"event\":\"gesture\"%s,\"where\":\"%s\",\"%s\":\"%s\"}",
	            js, unit, unit, esc);
	cq_switch_gate_set(1);
	hk = cq_hold_wait(glab, glablen);
	cq_switch_gate_set(0);
	return hk;
}

/* Deal with an instrument error. */
/* Return 0 to retry, 1 to abort */
static int ierror(inst *it, inst_code ic) {
	int ch;
	/* CHROMIQ_EXT: in JSON mode the console is a pipe — emit the error as an
	 * event and read the retry/quit answer from the command channel. */
	if (cq_json) {
		cq_emit_error("read_error", it->interp_error(it, ic));
		ch = cq_wait_char();
		return (ch == 0x03 || ch == 0x1b || ch == 'q' || ch == 'Q') ? 1 : 0;
	}
	empty_con_chars();
	printf("Got '%s' (%s) error.\nHit Esc or 'q' to give up, any other key to retry:%s",
	       it->inst_interp_error(it, ic), it->interp_error(it, ic),fl_end);
	do_fflush();
	ch = next_con_char();
	printf("\n");
	if (ch == 0x03 || ch == 0x1b || ch == 'q' || ch == 'Q')	/* ^C, Escape or Q */
		return 1;
	return 0;
}

/* CHROMIQ_EXT: the calibration the user asked for (K, or the Calibrate
 * button), from the strip or the patch loop. JSON mode only.
 *
 * Exactly one {"event":"cal_result"} per attempt: done, cancelled, failed or
 * unavailable. A cancel or "nothing to calibrate" leaves the session as it
 * was. A FAILURE locks reading: the instrument may now hold a calibration
 * measured off its tile (an i1Pro writes it into cal_factor[] before it
 * checks it), so nothing is read until a calibration succeeds. In the lock
 * the reader waits for one of two things: another {"cmd":"calibrate"}
 * (Try again), or the save chain -- quit, the give-up prompt
 * (strip_interrupted), quit -- which writes the .ti3 and ends the session.
 *
 * Returns 0 to carry on reading, 1 when the user stopped (the .ti3 is written
 * and "aborted" emitted; the caller frees and returns -1). */
static int cq_requested_calibration(inst *it) {
	int damaged = 0;

	for (;;) {
		int prompted = 0, r, ch;
		char detail[256], esc[512];

		printf("\nCalibrating the instrument at your request\n");
		do_fflush();
		cq_cal_request_scope(1);
		r = cq_run_requested_calibration(it, &prompted, detail, sizeof(detail));
		cq_cal_request_scope(0);

		if (r == CQ_CALREQ_DONE) {
			printf("Calibration complete\n");
			do_fflush();
			cq_emit_raw("{\"event\":\"cal_result\",\"result\":\"done\","
			            "\"prompted\":%s}", prompted ? "true" : "false");
			return 0;
		}
		if (!damaged && r == CQ_CALREQ_UNAVAILABLE) {
			printf("This instrument has nothing to calibrate\n");
			do_fflush();
			cq_emit_raw("{\"event\":\"cal_result\",\"result\":\"unavailable\"}");
			return 0;
		}
		if (!damaged && r == CQ_CALREQ_CANCELLED) {
			printf("Calibration cancelled, the previous calibration is kept\n");
			do_fflush();
			cq_emit_raw("{\"event\":\"cal_result\",\"result\":\"cancelled\","
			            "\"damaged\":false}");
			return 0;
		}
		damaged = 1;
		cq_json_escape(esc, sizeof(esc), detail);
		printf("Calibration failed%s%s. Nothing is read until a calibration "
		       "succeeds.\n", detail[0] ? ": " : "", detail);
		do_fflush();
		cq_emit_raw("{\"event\":\"cal_result\",\"result\":\"%s\","
		            "\"damaged\":true,\"detail\":\"%s\"}",
		            r == CQ_CALREQ_CANCELLED ? "cancelled" : "failed", esc);

		/* The lock. */
		for (;;) {
			if (cq_cal_take_request_ungated())
				break;                          /* Try again */
			ch = cq_poll_char();
			if (ch == CQ_KEY_NONE) {
				cq_sleep_poll();
				continue;
			}
			if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
				printf("\nStopped at user request!\n");
				printf("Hit Esc or 'q' to save and give up, any other key to stay:\n");
				do_fflush();
				cq_emit_simple("strip_interrupted");
				ch = cq_wait_char();
				if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
					cq_write_ti3_atomic();	/* never lose readings */
					cq_emit_simple("aborted");
					return 1;
				}
			}
			/* any other key: still locked */
		}
	}
}

/* CHROMIQ_EXT (item 43, 2026-11-24): ONE PRESS patch by patch, shared by
 * the chart's patch-by-patch loop and the spot session (--spot-session,
 * chromiq_spotsession.c), so both put exactly the same requests on the wire
 * for a reading: the requested calibration may start only while the
 * instrument waits here; a fresh group of presses; the lights (Beta); the
 * conditions (Beta) armed around the reading; the i1Pro 2 dual spot's lamp
 * half armed, then its UV half on the same patch (one unit); the conditions
 * record of the reading taken. Moved here unchanged from the patch loop. */
static inst_code cq_spot_read_once(inst *it, ipatch *val) {
	inst_code rv;
	/* CHROMIQ_EXT: a requested calibration may start only while
	 * the instrument waits here for the next patch. */
	if (cq_json)
		cq_cal_gate_set(1);
	cq_press_listen(0);		/* CHROMIQ_EXT: a fresh group */
	cq_lights_prompt();		/* CHROMIQ_EXT: lights (Beta) */
	cq_cond_arm(1);			/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
	if (cq_dd.on && cq_cond_live())	/* CHROMIQ_EXT: i1Pro 2 dual spot, the lamp half */
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_SPOT);
	cq_usbwatch_begin();	/* CHROMIQ_EXT 4.3.36: a reading begins */
	rv = it->read_sample(it, "SPOT", val, 1);
	if (cq_dd.on && cq_cond_live())	/* CHROMIQ_EXT: i1Pro 2 dual spot, the UV half */
		cq_dd_spot(&rv);
	cq_cond_after_read(rv, 1);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
	cq_cond_arm(0);
	if (cq_json)
		cq_cal_gate_set(0);
	return rv;
}

/* Read all the strips, and return nonzero on abort/error */
static int
read_strips(
instType itype,		/* Chart instrument type */
chcol **scols,		/* Location sorted pointers to cols (return values) */
instType *atype,	/* Return the instrument type used to read the chart */
int npat,			/* Total valid patches */
int totpa, 			/* Total passes (rows) */
int stipa,			/* Steps (patches) in pass (Excluding DTP51 Max/Min) */
int *pis,			/* Passes in each strip (rows in each sheet), 0 terminated */
alphix *paix,		/* Pass (row) index generators */
alphix *saix,		/* Step (patch) index generators */
int ixord,			/* Index order, 0 = pass then step */
int rstart,			/* Random start/chart id */
int rand,			/* Random order used  - can do auto strip ID & Bi-Dir */
int hex,			/* Hexagon test patches */
icompath *ipath,	/* Instrument path to open */
flow_control fc,	/* flow control */
double plen,		/* Patch length in mm (used by DTP20/41) */
double glen,		/* Gap length in mm  (used by DTP20/41) */
double tlen,		/* Trailer length in mm  (used by DTP41T) */
int trans,			/* Use transmission mode */
int emis,			/* Use emissive mode */
int displ,			/* 1 = Use display emissive mode, 2 = display bright rel. */
					/* 3 = display white rel. */
int ditype,			/* Display type selection charater */
inst_opt_filter fe,	/* Optional filter */
xcalstd scalstd,	/* X-Rite calibration standard to set */
xcalstd *ucalstd,	/* X-Rite calibration standard actually used */
int nocal,			/* Disable initial calibration */
int disbidi,		/* 1 = Disable automatic bi-directional strip recognition, 2 = force enable */
int highres,		/* Use high res spectral mode */
char *ccxxname,		/* Colorimeter Correction/Colorimeter Calibration name */
icxObserverType obType,	/* ccss observer */
xspect custObserver[3],	/* If obType = icxOT_custom */
double scan_tol,	/* Modify patch consistency tolerance */
int pbypatch,		/* Patch by patch measurement */
int xtern,			/* Use external (user supplied) values rather than instument read */
					/* 1 = Lab, 2 = XYZ */ 
int spectral,		/* Generate spectral info flag */
int uvmode,			/* ~~~ i1pro2 test mode ~~~ */
int accurate_expd,	/* Expected values can be assumed to be accurate */
int emit_warnings,	/* Emit warnings for wrong strip, unexpected value */
int doplot,			/* Plot each spectra in patch by patch mode */
a1log *log			/* verb, debug & error log */
) {
	inst *it = NULL;
	inst_mode  cap;		/* Mode capability */
	inst2_capability cap2;
	inst3_capability cap3;
	int n, i, j;
	int rmode = 0;		/* Read mode, 0 = spot, 1 = strip, 2 = xy, 3 = chart */
	int svdmode = 0;	/* Saved mode, 0 = no, 1 = use saved mode */
	inst_code rv;
	baud_rate br = baud_38400;	/* Target baud rate */
	int skipp = 0;		/* Initial strip readings to skip */
	int	nextrap = 0;	/* Number of extra patches for max and min */
	int ch;
	char *pfname = NULL;


	if (xtern == 0) {		/* Use instrument values */

		/* Instrument that the chart is set up for */
		if (itype == instDTP51) {
			skipp = 1;		/* First reading is the Max density patch */
			nextrap = 2;
		}

		/* CHROMIQ_EXT: --replay swaps in the scripted instrument; --json
		 * swaps the key source (commands instead of console) while keeping
		 * the identical uih classification and context. */
		if (cq_replay_active()) {
			inst_reset_uih();
			it = cq_new_replay_inst(log,
			        cq_json ? cq_uicallback : inst_get_uicallback(),
			        inst_get_uicontext());
		} else if (cq_json) {
			inst_reset_uih();
#ifdef CQ_FAKE_USB_TEST
			/* tests only (tests/spot_session_wire_test.c): the REAL driver
			 * on a fake USB layer; never in a shipped build */
			it = cq_test_new_inst(log, cq_uicallback, inst_get_uicontext());
#else
			it = new_inst(ipath, 0, log, cq_uicallback, inst_get_uicontext());
#endif
		} else
			it = new_inst(ipath, 0, log, DUIH_FUNC_AND_CONTEXT);
		if (it == NULL) {
			printf("Unknown, inappropriate or no instrument detected\n");
			cq_emit_error("no_instrument", "");
			if (pfname != NULL)
				free(pfname);
			return -1;
		}

		cq_guard_inst(it);	/* CHROMIQ_EXT: always let the instrument go */

#ifdef TEST_EVENT_CALLBACK
		it->set_event_callback(it, test_event_callback, (void *)it);
#else
		/* CHROMIQ_EXT (#202): in JSON mode take the ready-to-scan moment
		 * ourselves, so ChromIQ can time a strip from the beep (Knut,
		 * 5943245399). Registering a callback stops the driver beeping by
		 * itself (i1pro_imp.c:3198-3203), so cq_event_callback plays that
		 * same beep. Console mode is untouched. */
		if (cq_json)
			it->set_event_callback(it, cq_event_callback, (void *)it);
#endif

		/* Establish communications */
		if ((rv = it->init_coms(it, br, fc, 15.0)) != inst_ok) {
			printf("Establishing communications with instrument failed with message '%s' (%s)\n",
			       it->inst_interp_error(it, rv), it->interp_error(it, rv));
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}

		/* Set it up the way we want */
		if ((rv = it->init_inst(it)) != inst_ok) {
			printf("Initialising instrument failed with message '%s' (%s)\n",
			       it->inst_interp_error(it, rv), it->interp_error(it, rv));
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}
		/* CHROMIQ_EXT: Argyll's USB signal handlers are in place now; ours
		 * go in front of them, so Ctrl+C or SIGTERM always ends us. */
		if (cq_json)
			cq_exit_guard_signals();

		/* For reflective */
		if (emis == 0 && trans == 0) {

			/* set XRGA conversion */
			if (scalstd != xcalstd_none) {
				if ((rv = it->get_set_opt(it, inst_opt_set_xcalstd, scalstd)) != inst_ok) {
					printf("Warning: Setting calibration standard not supported by instrument\n");
				}
			}
	
			/* Get actual XRGA conversion */
			if (ucalstd != NULL) {
				if ((rv = it->get_set_opt(it, inst_opt_get_xcalstd, ucalstd)) != inst_ok) {
					*ucalstd = xcalstd_none;
				}
			}
		}

		*atype = it->get_itype(it);		/* Actual instrument type */
		if (*atype != itype)
			a1logv(log, 1, "Warning: chart is for %s, using instrument %s\n",inst_name(itype),inst_name(*atype));

		/* ChromIQ #131: report the ACTUAL connected model, not the chart's
		 * instrument. Argyll distinguishes instI1Pro / instI1Pro2 / instI1Pro3,
		 * while a chart only records the family — so this is the only place the
		 * real model is known. ChromIQ uses it to pick that model's sampling
		 * rate for the per-patch pace calculation. */
		cq_emit_raw("{\"event\":\"instrument\",\"model\":\"%s\",\"chart_model\":\"%s\"}",
		            inst_name(*atype), inst_name(itype));
		/* 4.3.59: which wavelength offset an i1Pro 2 reads with as it was opened (the
		 * restored calibration file or the factory filters); the log only, nothing sent */
		cq_emit_wavelength(it, "open");
		cq_emit_first_i1pro(it);	/* 4.3.122: the same for a first i1Pro */

		{
			int ccssset = 0;
			inst_mode mode = 0;

			it->capabilities(it, &cap, &cap2, &cap3);

			if (trans) {
				if (!IMODETST(cap, inst_mode_transmission)) {
					printf("Need transmission reading capability,\n");
					printf("and instrument doesn't support it\n");
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}

			} else if (emis || displ) {

				if (emis) {
					if (it->check_mode(it, inst_mode_emis_spot) != inst_ok
					 && it->check_mode(it, inst_mode_emis_strip) != inst_ok) {
						printf("Need emissive spot or strip reading capability\n");
						printf("and instrument doesn't support it\n");
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
				} else {
					/* Should we allow for non-adaptive mode ? */
					if (it->check_mode(it, inst_mode_emis_spot) != inst_ok) {
						printf("Need emissive reading capability\n");
						printf("and instrument doesn't support it\n");
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
				}

			} else {	/* reflectance */
				if (!IMODETST(cap, inst_mode_reflection)) {
					printf("Need reflection spot, strip, xy or chart reading capability,\n");
					printf("and instrument doesn't support it\n");
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}

			/* Set display type or calibration mode */
			if (ditype != 0) {

				if (cap2 & inst2_disptype) {
					int ix;
					if ((ix = inst_get_disptype_index(it, ditype, 0)) < 0) {
						printf("Setting display type ix %d failed\n",ix);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
		
					if ((rv = it->set_disptype(it, ix)) != inst_ok) {
						printf("Setting display type ix %d not supported by instrument\n",ix);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
				} else
					printf("Display type ignored - instrument doesn't support display type selection\n");
			}

			if (spectral && !IMODETST(cap, inst_mode_spectral)) {
				printf("Warning: Instrument isn't capable of spectral measurement\n");
				spectral = 0;
			}

			/* Colorimeter Correction Matrix */
			if (ccxxname[0] != '\000') {
				ccss *cs = NULL;
				ccmx *cx = NULL;

				if ((cx = new_ccmx()) == NULL) {
					printf("\nnew_ccmx failed\n");
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				if (cx->read_ccmx(cx,ccxxname) == 0) {
					if ((cap2 & inst2_ccmx) == 0) {
						printf("\nInstrument doesn't have Colorimeter Correction Matrix capability\n");
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					if ((rv = it->col_cor_mat(it, cx->dtech, cx->cc_cbid, cx->matrix)) != inst_ok) {
						printf("\nSetting Colorimeter Correction Matrix failed with error :'%s' (%s)\n",
					     	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
						cx->del(cx);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					cx->del(cx);
				} else {
					cx->del(cx);
					cx = NULL;
					
					/* CCMX failed, try CCSS */
					if ((cs = new_ccss()) == NULL) {
						printf("\nnew_ccss failed\n");
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					if (cs->read_ccss(cs,ccxxname)) {
						printf("\nReading CCMX/CCSS File '%s' failed with error %d:'%s'\n",
					     	       ccxxname, cs->e.c, cs->e.m);
						cs->del(cs);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					if ((cap2 & inst2_ccss) == 0) {
						printf("\nInstrument doesn't have Colorimeter Calibration Spectral Sample capability\n");
						cs->del(cs);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					if ((rv = it->get_set_opt(it, inst_opt_set_ccss_obs, obType, custObserver)) != inst_ok) {
						printf("\nSetting CCSS observer failed with error :'%s' (%s)\n",
					     	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
						cs->del(cs);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					if ((rv = it->col_cal_spec_set(it, cs->dtech, cs->samples, cs->no_samp)) != inst_ok) {
						printf("\nSetting Colorimeter Calibration Spectral Samples failed with error :'%s' (%s)\n",
					     	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
						cs->del(cs);
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					ccssset = 1;
					cs->del(cs);
				}
			}

			/* If non-standard observer wasn't set by a CCSS file above */
			if (obType != icxOT_default && (cap2 & inst2_ccss) && ccssset == 0) {
				if ((rv = it->get_set_opt(it, inst_opt_set_ccss_obs, obType, custObserver)) != inst_ok) {
					printf("\nSetting CCSS observer failed with error :'%s' (%s)\n",
				     	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}

			/* set reflective mode filters  */
			if (fe != inst_opt_filter_unknown) {
				if ((rv = it->get_set_opt(it, inst_opt_set_filter, fe)) != inst_ok) {
					printf("Setting requested filter not supported by instrument\n");
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}

			/* Disable initial calibration of machine if selected */
			if (nocal != 0){
				if ((rv = it->get_set_opt(it,inst_opt_noinitcalib, 0)) != inst_ok) {
					printf("Setting no-initial calibrate failed with '%s' (%s)\n",
				       it->inst_interp_error(it, rv), it->interp_error(it, rv));
					printf("Disable inital-calibrate not supported\n");
				}
			}

			/* CHROMIQ_EXT (R4, 4.3.39): which filter the i1Pro family's
			 * driver says it reads through, so ChromIQ can record the
			 * measurement condition actually used. The i1Pro / i1Pro 2
			 * answer from the calibration data read at open (a physical
			 * UV-cut filter, i1pro.c inst_stat_get_filter), the i1Pro 3
			 * from its selected mode (i1pro3.c): no request goes to the
			 * instrument. Reflective readings only. */
			if (cq_json && !trans && !emis && !displ
			 && (it->dtype == instI1Pro || it->dtype == instI1Pro2
			  || it->dtype == instI1Pro3)) {
				inst_opt_filter pf = inst_opt_filter_unknown;
				const char *pn = "unknown";
				if (it->get_set_opt(it, inst_stat_get_filter, &pf) == inst_ok) {
					if (pf == inst_opt_filter_none) pn = "none";
					else if (pf == inst_opt_filter_UVCut) pn = "uvcut";
					else if (pf == inst_opt_filter_D50) pn = "d50";
					else if (pf == inst_opt_filter_D65) pn = "d65";
					else if (pf == inst_opt_filter_pol) pn = "polarised";
				}
				cq_emit_raw("{\"event\":\"filter\",\"filter\":\"%s\"}", pn);
			}

			/* If it battery powered, show the status of the battery */
			if ((cap2 & inst2_has_battery)) {
				double batstat = 0.0;
				if ((rv = it->get_set_opt(it, inst_stat_battery, &batstat)) != inst_ok) {
					printf("\nGetting instrument battery status failed with error :'%s' (%s)\n",
			       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				printf("The battery charged level is %.0f%%\n",batstat * 100.0);
			}

			if (scan_tol != 1.0) {
				if (cap2 & inst2_has_scan_toll) {
					inst_code ev;
					if ((ev = it->get_set_opt(it, inst_opt_scan_toll, scan_tol)) != inst_ok) {
						printf("\nSetting patch consistency tolerance to %f failed with error :'%s' (%s)\n",
				       	       scan_tol, it->inst_interp_error(it, ev), it->interp_error(it, ev));
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
				} else {
					a1logv(log, 1, "Modified patch consistency tolerance ignored - instrument doesn't support it\n");
				}
			}

			/* Should look at instrument type & user spec ??? */
			if (trans) {
				if (pbypatch
				 && it->check_mode(it, inst_mode_trans_spot) == inst_ok) {
					mode = inst_mode_trans_spot;
					rmode = 0;
				} else if (it->check_mode(it, inst_mode_trans_chart) == inst_ok) {
					mode = inst_mode_trans_chart;
					rmode = 3;
				} else if (it->check_mode(it, inst_mode_trans_xy) == inst_ok) {
					mode = inst_mode_trans_xy;
					rmode = 2;
				} else if (it->check_mode(it, inst_mode_trans_strip) == inst_ok) {
					mode = inst_mode_trans_strip;
					rmode = 1;
				} else {
					mode = inst_mode_trans_spot;
					rmode = 0;
				}
			} else if (displ) {
				/* We assume a display mode will always be spot by spot */
				mode = inst_mode_emis_spot;
				rmode = 0;
			} else if (emis) {
				if (pbypatch
				 && it->check_mode(it, inst_mode_emis_spot) == inst_ok) {
					mode = inst_mode_emis_spot;
					rmode = 0;
				} else if (it->check_mode(it, inst_mode_emis_strip) == inst_ok) {
					mode = inst_mode_emis_strip;
					rmode = 1;
				} else {
					mode = inst_mode_emis_spot;
					rmode = 0;
				}
			} else {	/* Reflectance */
				inst_stat_savdrd sv = inst_stat_savdrd_none;

				/* See if instrument has a saved mode, and if it has data that */
				/* could match this chart */
				if (IMODETST(cap, inst_mode_s_reflection)) {

					a1logv(log, 2, "Instrument has a svaed chart mode\n");

					if ((rv = it->get_set_opt(it, inst_stat_saved_readings, &sv)) != inst_ok) {
						printf("Getting saved reading status failed with error :'%s' (%s)\n",
				       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}

					if (sv & inst_stat_savdrd_chart) {
						int no_patches, no_rows, pat_per_row, chart_id, missing_row;

						a1logv(log, 2, "There is a saved chart\n");

						if ((rv = it->get_set_opt(it, inst_stat_s_chart,
						    &no_patches, &no_rows, &pat_per_row, &chart_id, &missing_row))
							                                                      != inst_ok) {
							printf("Getting saved chart details failed with error :'%s' (%s)\n",
					       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}

						if (npat != no_patches || totpa != no_rows
						 || stipa != pat_per_row || rstart != chart_id) {
							printf("Can't use saved chart because it doesn't match\n");
							sv &= ~inst_stat_savdrd_chart;
						}

						if (missing_row >= 0) {
							printf("Can't use saved chart because row %d hasn't been read\n",missing_row);
							sv &= ~inst_stat_savdrd_chart;
						}
					}

					if (sv & inst_stat_savdrd_xy) {
						int nstr;
						int no_sheets, no_patches, no_rows, pat_per_row;

						/* Count the number of strips (sheets) */
						for (nstr = 0; pis[nstr] != 0; nstr++)
							;

						if ((rv = it->get_set_opt(it, inst_stat_s_xy,
						    &no_sheets, &no_patches, &no_rows, &pat_per_row)) != inst_ok) {
							printf("Getting saved sheet details failed with error :'%s' (%s)\n",
					       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}

						if (nstr != no_sheets || npat != no_patches
						 || totpa != no_rows || stipa != pat_per_row) {
							a1logv(log, 1, "Can't use saved sheets because they don't match chart\n");
							a1logv(log, 1, "Got %d sheets, expect %d. Got %d patches, expect %d.\n",
							       no_sheets,nstr,no_patches,npat);
							a1logv(log, 1, "Got %d rows, expect %d. Got %d patches per row, expect %d.\n",
							       no_rows,totpa,pat_per_row,stipa);
							sv &= ~inst_stat_savdrd_xy;
						}
					}

					if (sv & inst_stat_savdrd_strip) {
						int no_patches, no_rows, pat_per_row;

						if ((rv = it->get_set_opt(it, inst_stat_s_strip,
						    &no_patches, &no_rows, &pat_per_row)) != inst_ok) {
							printf("Getting saved strip details failed with error :'%s' (%s)\n",
					       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}

						if (npat != no_patches || totpa != no_rows || stipa != pat_per_row) {
							a1logv(log, 1, "Can't use saved strips because they don't match chart\n");
							sv &= ~inst_stat_savdrd_strip;
						}
					}

					if (sv & inst_stat_savdrd_spot) {
						int no_patches;

						if ((rv = it->get_set_opt(it, inst_stat_s_spot, &no_patches)) != inst_ok) {
							printf("Getting saved spot details failed with error :'%s' (%s)\n",
					       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}

						if (npat != no_patches) {
							a1logv(log, 1, "Can't use saved spots because they don't match chart - got %d patches, expect %d\n",no_patches,npat);
							sv &= ~inst_stat_savdrd_spot;
						}
					}
				}

				if (pbypatch
				        && it->check_mode(it, inst_mode_s_ref_spot) == inst_ok
				        && (sv & inst_stat_savdrd_spot)) {
					mode = inst_mode_s_ref_spot;
					svdmode = 1;
					rmode = 0;

				} else if (it->check_mode(it, inst_mode_s_ref_chart) == inst_ok
				        && (sv & inst_stat_savdrd_chart)) {
					mode = inst_mode_s_ref_chart;
					svdmode = 1;
					rmode = 3;

				} else if (it->check_mode(it, inst_mode_s_ref_xy) == inst_ok
				        && (sv & inst_stat_savdrd_xy)) {
					mode = inst_mode_s_ref_xy;
					svdmode = 1;
					rmode = 2;

				} else if (it->check_mode(it, inst_mode_s_ref_strip) == inst_ok
				        && (sv & inst_stat_savdrd_strip)) {
					mode = inst_mode_s_ref_strip;
					svdmode = 1;
					rmode = 1;

				} else if (it->check_mode(it, inst_mode_s_ref_spot) == inst_ok
				        && (sv & inst_stat_savdrd_spot)) {
					mode = inst_mode_s_ref_spot;
					svdmode = 1;
					rmode = 0;

				} else if (pbypatch 
				        && it->check_mode(it, inst_mode_ref_spot) == inst_ok) {
					mode = inst_mode_ref_spot;
					rmode = 0;

				} else if (it->check_mode(it, inst_mode_ref_chart) == inst_ok) {
					mode = inst_mode_ref_chart;
					rmode = 3;

				} else if (it->check_mode(it, inst_mode_ref_xy) == inst_ok) {
					mode = inst_mode_ref_xy;
					rmode = 2;

				} else if (it->check_mode(it, inst_mode_ref_strip) == inst_ok) {
					mode = inst_mode_ref_strip;
					rmode = 1;

				} else {
					mode = inst_mode_ref_spot;
					rmode = 0;
				}
			}
			if (spectral)
				mode |= inst_mode_spectral;

			if (highres) {
				if (IMODETST(cap, inst_mode_highres)) {
					mode |= inst_mode_highres;
				} else {
					a1logv(log, 1, "high resolution ignored - instrument doesn't support high res. mode\n");
				}
			}

			// ~~~ i1pro2 test code ~~~ */
			if (uvmode) {
				if (!IMODETST(cap, inst_mode_ref_uv)) {
					warning("UV measurement mode requested, but instrument doesn't support this mode");
					uvmode = 0;
				} else {
					mode |= inst_mode_ref_uv;
				}
			}

			if ((rv = it->set_mode(it, mode)) != inst_ok) {
				printf("\nSetting instrument mode failed with error :'%s' (%s)\n",
			     	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}
			it->capabilities(it, &cap, &cap2, &cap3);
		}
	}

	/* CHROMIQ_EXT: XY (SpectroScan) and chart (i1iSis/DTP70) modes are gated
	 * behind a Settings → Beta opt-in (--xychart). When it's off, hand them
	 * back to the caller so it re-runs stock chartread over a PTY (where the
	 * console prompts these modes still use actually work). The engine covers
	 * these modes only when explicitly enabled. */
	if (cq_json && !cq_xychart && (rmode == 2 || rmode == 3)) {
		cq_emit_raw("{\"event\":\"mode_fallback\",\"mode\":\"%s\"}",
		            rmode == 2 ? "xy" : "chart");
		it->del(it);
		if (pfname != NULL)
			free(pfname);
		return -1;
	}

	/* CHROMIQ_EXT 4.3.36: which USB step failed, for the error event of a
	 * reading that ends in a communication failure. READ-ONLY: it watches
	 * the transfers the driver makes and changes none (chromiq_usbwatch.h).
	 * The i1Pro family and the i1Pro 3 only, never in a replay. */
	if (xtern == 0 && cq_json && it != NULL && !cq_replay_active()) {
		if (it->dtype == instI1Pro || it->dtype == instI1Pro2)
			cq_usbwatch_install(it->icom, CQ_UW_I1PRO);
		else if (it->dtype == instI1Pro3)
			cq_usbwatch_install(it->icom, CQ_UW_I1PRO3);
	}

	/* CHROMIQ_EXT: the i1Pro 2 lights (Beta), before the first calibration.
	 * Without --i1pro2-lights this does nothing at all. */
	if (xtern == 0)
		cq_lights_for_session(it, rmode, emis, trans, displ);
	/* CHROMIQ_EXT: the ruler check (Beta). Without --ruler nothing at all. */
	if (xtern == 0)
		cq_ruler_for_session(it, rmode, emis, trans, displ);
	/* CHROMIQ_EXT: the i1Pro 2 dual scan (review 2026-11-18): a dual
	 * measurement is never continued as a single scan or with another
	 * factor. Stops the session before anything is read or written. */
	if (xtern == 0 && cq_json) {
		const char *mx = cq_dual_resume_refusal();
		if (mx != NULL) {
			cq_emit_error(mx, "");
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}
	}
	/* CHROMIQ_EXT: M0/M1/M2 (Beta). Without --condition-dir nothing at all. */
	if (xtern == 0)
		cq_cond_for_session(it, rmode, emis, trans, displ, fe);

	/* -------------------------------------------------- */
	if (rmode == 3) {		/* For chart mode, read all at once */
		int chid;			/* Chart ID number */
		ipatch *vals;		/* Array of values */

		if (svdmode)
			printf("Reading chart from values saved in instrument\n");
		else  {
			/* ~~999 ??? Need to setup trigger and wait for it appropriately ???  */
			printf("Reading the whole chart in one go\n");
		}
		cq_emit_simple("chart_reading");	/* CHROMIQ_EXT */

		/* Allocate space for patches */
		if ((vals = (ipatch *)calloc(sizeof(ipatch), npat)) == NULL)
			error("Malloc failed!");

		/* Initialise return values */
		for (i = 0; i < npat; i++) {
			strncpy(vals[i].loc, scols[i]->loc, ICOM_MAX_LOC_LEN-1);
			vals[i].loc[ICOM_MAX_LOC_LEN-1] = '\000';
			vals[i].XYZ_v = 0;
		}

		for (;;) {		/* retry loop */
			if ((rv = it->read_chart(it, npat, totpa, stipa, pis, rstart, vals)) == inst_ok)
				break;
			if (ierror(it, rv) == 0)	/* Ignore */
				continue;
			break;						/* Abort */
		}
		if (rv != inst_ok) {
			free(vals);
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}

		printf("Chart read OK\n");

		/* Transfer the values */
		/* We assume they are all in the right order */
		for (i = 0; i < npat; i++) {
			/* Copy XYZ */
			if (vals[i].XYZ_v == 0)
				error("Instrument didn't return XYZ value for patch %d, loc %s",i,scols[i]->loc);
			for (j = 0; j < 3; j++)
				scols[i]->XYZ[j] = vals[i].XYZ[j];

			/* Copy spectral */
			if (vals[i].sp.spec_n > 0) {
				scols[i]->sp = vals[i].sp;
			}
			scols[i]->mtype = vals[i].mtype;
			scols[i]->mcond = vals[i].mcond;
			scols[i]->rr = 1;		/* Has been read */
		}
		free(vals);

		/* CHROMIQ_EXT: publish the whole-chart result + autosave. */
		cq_emit_chart_read("chart_read", scols, npat);
		cq_write_ti3_atomic();


	/* -------------------------------------------------- */
	/* !!! Hmm. Should really allow user to navigate amongst the sheets, */
	/* !!! and skip any sheets already read. */
	} else if (rmode == 2) { /* For xy mode, read each sheet */
		ipatch *vals;
		int nsheets, sheet;		/* Total sheets/current sheet (sheet == pass) */
		int rpat = npat;		/* Remaining total patches */
		int pai;				/* Overall pass index */
		int sti;				/* Overall step index */
		char *pn[3] = { NULL, NULL, NULL} ;	/* Location 1/2/3 Pass name (letters) */
		char *sn[3] = { NULL, NULL, NULL} ;	/* Location 1/2/3 Step name (numbers) */
		int k;
		
		{	/* Figure the maximum number sheets and of patches in a sheet, for allocation */
			int lpaist = 0;			/* Largest number of passes in strip/sheet */
			for (nsheets = 0; pis[nsheets] != 0; nsheets++) {
				if (pis[nsheets] > lpaist)
					lpaist = pis[nsheets];
			}

			if ((vals = (ipatch *)calloc(sizeof(ipatch), (lpaist * stipa))) == NULL)
				error("Malloc failed!");
		}

		/* Make sure we can access the instrument table */
		if (cap2 & inst2_xy_holdrel) {
			it->xy_clear(it);
		}

		/* XY mode doesn't use the trigger mode */

		/* For each pass (==sheet) */
		for (sheet = 1, pai = sti = 0; pis[sheet-1] != 0; sheet++) {
			int isti = sti;	/* Initial sti */
			int paist;		/* Passes in current Strip (== columns in current sheet) */ 
			int rnpatch;	/* Rounded up (inc. padding) Patches in current pass (sheet) */
			int npatch;		/* Patches in pass (sheet), excluding padding */
			int fspipa;		/* First pass steps in pass */
			int nloc;		/* Number of fiducial locations needed */
			double ox = 0.0, oy = 0.0;		/* Origin */
			double ax = 1.0, ay = 0.0;		/* pass increment */
			double aax = 0.0, aay = 0.0;	/* pass offset for hex odd steps */
			double px = 0.0, py = 1.0;		/* step (==patch) increment */

			fspipa = stipa;
			paist = pis[sheet-1];			/* columns (letters) in sheet (strip) */
			npatch = rnpatch = paist * stipa;	/* Total patches including padding */
			if (npatch > rpat) {				/* This is a non-full pass */
				if (paist == 1) {
					fspipa -= (npatch - rpat);/* Last patch in first strip */
					if (fspipa < 1)
						error ("Assert in read_strips, fspipa = %d",fspipa);
				}
				npatch = rpat;				/* Total patches excluding padding */
			}

			nloc = 3;
			if (paist == 1) {
				nloc = 2;					/* Only one strip, so only 2 locations needed */
				if (fspipa == 1)
					nloc = 1;				/* Only one strip, one patch, so one location */
			}
			for (k = 0; k < 3; k++) {
				if (pn[k] != NULL)
					free(pn[k]);
				if (sn[k] != NULL)
					free(sn[k]);
			}
			pn[0] = paix->aix(paix, pai);			/* First pass (letter) */
			sn[0] = saix->aix(saix, 0);				/* First step (patch) (number) */
			pn[1] = paix->aix(paix, pai);			/* First pass (letter) */
			sn[1] = saix->aix(saix, 0 + fspipa-1);	/* Last step (patch) (number) */
			pn[2] = paix->aix(paix, pai + paist-1);	/* Last pass (letter) */
			sn[2] = saix->aix(saix, 0);				/* First step (patch) (number) */

			empty_con_chars();
			if (sheet == 1) {
				printf("Please place sheet %d of %d on table, then\n",sheet, nsheets);
			} else
				printf("\nPlease remove previous sheet, then place sheet %d of %d on table, then\n",sheet, nsheets);
				printf("hit return to continue, Esc or 'q' to give up%s",fl_end); do_fflush();
				cq_emit_raw("{\"event\":\"xy_place_sheet\",\"sheet\":%d,\"total\":%d}",
				            sheet, nsheets);	/* CHROMIQ_EXT */
				if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
					printf("\n");
					for (k = 0; k < 3; k++) {
						if (pn[k] != NULL)
							free(pn[k]);
						if (sn[k] != NULL)
							free(sn[k]);
					}
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			printf("\n");

			if (cap2 & inst2_xy_holdrel) {

				/* Hold table */
				for (;;) {		/* retry loop */
					if ((rv = it->xy_sheet_hold(it)) == inst_ok)
						break;
					if (ierror(it, rv) == 0)	/* Ignore */
						continue;
					break;						/* Abort */
				}
				if (rv != inst_ok) {
					for (k = 0; k < 3; k++) {
						if (pn[k] != NULL)
							free(pn[k]);
						if (sn[k] != NULL)
							free(sn[k]);
					}
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}

			if (cap2 & inst2_xy_locate) {
				int ll;
				double x[3], y[3];

				/* Allow user location of points */
				for (;;) {		/* retry loop */
					if ((rv = it->xy_locate_start(it)) == inst_ok)
						break;
					if (ierror(it, rv) == 0)	/* Ignore */
						continue;
					break;						/* Abort */
				}
				if (rv != inst_ok) {
					for (k = 0; k < 3; k++) {
						if (pn[k] != NULL)
							free(pn[k]);
						if (sn[k] != NULL)
							free(sn[k]);
					}
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}

				/* For each location point */
				for (ll = 0; ll < nloc; ll++) {
					empty_con_chars();
					printf("\nUsing the XY table controls, locate patch %s%s with the sight,\n",
					        pn[ll], sn[ll]);
					printf("then hit return to continue, Esc or 'q' to give up%s",fl_end); do_fflush();
						cq_emit_raw("{\"event\":\"xy_locate\",\"patch\":\"%s%s\"}",
						            pn[ll], sn[ll]);	/* CHROMIQ_EXT */
						if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							for (k = 0; k < 3; k++) {
								if (pn[k] != NULL)
									free(pn[k]);
								if (sn[k] != NULL)
									free(sn[k]);
							}
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
					printf("\n");

					for (;;) {		/* retry loop */
						if ((rv = it->xy_get_location(it, &x[ll], &y[ll])) == inst_ok)
							break;
						if (ierror(it, rv) == 0)	/* Ignore */
							continue;
						break;						/* Abort */
					}
					if (rv != inst_ok) {
						for (k = 0; k < 3; k++) {
							if (pn[k] != NULL)
								free(pn[k]);
							if (sn[k] != NULL)
								free(sn[k]);
						}
						it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
				}

				/* We're done with user control */
				for (;;) {		/* retry loop */
					if ((rv = it->xy_locate_end(it)) == inst_ok)
						break;
					if (ierror(it, rv) == 0)	/* Ignore */
						continue;
					break;						/* Abort */
				}
				if (rv != inst_ok) {
					for (k = 0; k < 3; k++) {
						if (pn[k] != NULL)
							free(pn[k]);
						if (sn[k] != NULL)
							free(sn[k]);
					}
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}

				/* Convert point locations into navigation values */
				ox = x[0];
				oy = y[0];
				if (hex) {
					double kk = sqrt(1.0/3.0);
					double nn = fspipa - 1.0;
					if (((fspipa-1) & 1) == 0) {	/* [0] & [1] are lined up */
						if (nloc == 3) {
							px = (x[1] - x[0])/nn;
							py = (y[1] - y[0])/nn;
							ax = (x[2] - x[0])/(paist-1);
							ay = (y[2] - y[0])/(paist-1);
							aax = 0.5 * ax;
							aay = 0.5 * ay;
						} else if (nloc == 2) {
							px = (x[1] - x[0])/nn;
							py = (y[1] - y[0])/nn;
							aax = kk * py;			/* Scale and rotate */
							aay = kk * -px;
						}
					} else {						/* [0] & [1] are offset by aa[xy] */
						if (nloc == 3) {
							ax = (x[2] - x[0])/(paist-1);
							ay = (y[2] - y[0])/(paist-1);
							aax = 0.5 * ax;
							aay = 0.5 * ay;
							px = (x[1] - x[0] - aax)/nn;
							py = (y[1] - y[0] - aay)/nn;
						} else if (nloc == 2) {
							px =  (nn * (x[1] - x[0]) - kk * (y[1] - y[0]))/(kk * kk + nn * nn);
							py =  (nn * (y[1] - y[0]) + kk * (x[1] - x[0]))/(kk * kk + nn * nn);
							aax = kk * py;			/* Scale and rotate */
							aay = kk * -px;
						}
					}

				} else {	/* Rectangular patches */
					if (paist > 1) {
						ax = (x[2] - x[0])/(paist-1);
						ay = (y[2] - y[0])/(paist-1);
					}
					if (fspipa > 1) {
						px = (x[1] - x[0])/(fspipa-1);
						py = (y[1] - y[0])/(fspipa-1);
					}
					aax = aay = 0.0;
				}
			}

			/* Read the sheets patches */
			for (;;) {		/* retry loop */
				if ((rv = it->read_xy(it, paist, stipa, npatch, pn[0], sn[0],
					                  ox, oy, ax, ay, aax, aay, px, py, vals)) == inst_ok)
					break;
				if (ierror(it, rv) == 0)	/* Ignore */
					continue;
				break;						/* Abort */
			}
			if (rv != inst_ok) {
				for (k = 0; k < 3; k++) {
					if (pn[k] != NULL)
						free(pn[k]);
					if (sn[k] != NULL)
						free(sn[k]);
				}
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}

			printf("Sheet %d of %d read OK\n",sheet, nsheets);

			/* Transfer the values */
			/* We assume they are all in the right order */
			for (i = 0; i < npatch; i++, sti++) {
				/* Copy XYZ */
				if (vals[i].XYZ_v == 0)
					error("Instrument didn't return XYZ value for patch %d, loc %s",i,scols[sti]->loc);
				for (j = 0; j < 3; j++)
					scols[sti]->XYZ[j] = vals[i].XYZ[j];

				/* Copy spectral */
				if (vals[i].sp.spec_n > 0) {
					scols[sti]->sp = vals[i].sp;
				}
				scols[sti]->rr = 1;		/* Has been read */
			}

			/* CHROMIQ_EXT: publish this sheet's readings + autosave, so a
			 * multi-sheet XY run never loses a completed sheet. The GUI dedups
			 * by patch box, so re-sending all read patches is harmless. */
			cq_emit_chart_read("xy_sheet_read", scols, npat);
			cq_write_ti3_atomic();


			if (cap2 & inst2_xy_holdrel) {

				/* Release table and reset head */
				for (;;) {		/* retry loop */
					if ((rv = it->xy_clear(it)) == inst_ok)
						break;
					if (ierror(it, rv) == 0)	/* Ignore */
						continue;
					break;						/* Abort */
				}
				if (rv != inst_ok) {
					for (k = 0; k < 3; k++) {
						if (pn[k] != NULL)
							free(pn[k]);
						if (sn[k] != NULL)
							free(sn[k]);
					}
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}

			pai += paist;		/* Tracj next first pass in strip */
			rpat -= npatch;		/* Track remaining patches */
		}	/* Next pass/sheet */

		for (k = 0; k < 3; k++) {
			if (pn[k] != NULL)
				free(pn[k]);
			if (sn[k] != NULL)
				free(sn[k]);
		}
		free(vals);

		printf("\nPlease remove last sheet from table\n");

	/* -------------------------------------------------- */
	} else if (rmode == 1) {	/* For strip mode, simply read each strip */
		int uswitch = 0;		/* 0 if switch can be used, 1 if switch or keyboard */
		ipatch *vals;			/* Values read for a strip pass */
		int incflag = 0;		/* 0 = no change, 1 = increment, 2 = inc unread, */
								/* -1 = decrement, -2 = done */
		int stix;				/* Strip index */
		int pai;				/* Current pass/row in current strip */
		int oroi;				/* Overall row index */
		double cq_scan_ms = -1.0;	/* CHROMIQ_EXT: trigger to end of scan */
		inst_code sl_rv = inst_ok;	/* CHROMIQ_EXT 4.3.148: what read_strip itself said */

		if (
		    itype != instDTP20 &&
	        !rand && disbidi == 2) {
			warning("Bi-directional strip recognition may not work without randomized patch locations");
		}

		/* Do any needed calibration before the user places the instrument on a desired spot */
		/* CHROMIQ_EXT: -N means the user asked NOT to be calibrated before
		 * reading, so honour it here too. Upstream skips only the driver's
		 * start-up calibration and then asks again at this point, which reads
		 * as the flag being ignored (Knut, #131 2026-07-27 — he saw it in
		 * patch-by-patch mode). If the instrument truly refuses to read, the
		 * in-loop inst_needs_cal handler still asks, at the moment it matters. */
		if (nocal == 0 && cq_dd.on && !cq_dd.cal.have_uv_tile) {
			/* CHROMIQ_EXT: the i1Pro 2 dual scan needs a calibration that
			 * also reads the tile with the UV LED, at the reading's own
			 * exposure: a white calibration now (a restored one has none).
			 * 4.3.58 (item 40): AND everything a normal start asks for, the
			 * LED wavelength calibration and the dark first: the white
			 * alone left every dual reading about 1 nm off
			 * (chromiq_dualcal.h). */
			rv = cq_handle_calibrate(it, cq_dual_startup_calt(it->needs_calibration(it)),
			                         inst_calc_none, 0);
			if (rv != inst_ok) {
				printf("\nCalibration failed with error :'%s' (%s)\n",
	       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}
		} else if (nocal == 0 && (it->needs_calibration(it) & inst_calt_n_dfrble_mask)) {
			rv = cq_json
			   ? cq_handle_calibrate(it, inst_calt_needed, inst_calc_none, 0)
			   : inst_handle_calibrate(it, inst_calt_needed, inst_calc_none, NULL, NULL, 0);
			if (rv != inst_ok) {
				printf("\nCalibration failed with error :'%s' (%s)\n",
	       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}
		}

		/* Enable (switch or user) via uicallback trigger if possible */
		if (cap2 & inst2_user_switch_trig) {
			rv = it->get_set_opt(it, inst_opt_trig_user_switch);
			uswitch = 2;

		/* Or use just switch trigger */
		} else if (cap2 & inst2_switch_trig) {
			rv = it->get_set_opt(it, inst_opt_trig_switch);
			uswitch = 1;

		/* Or go for user vi uicallback trigger */
		} else if (cap2 & inst2_user_trig) {
			rv = it->get_set_opt(it, inst_opt_trig_user);

		/* Or something is wrong with instrument capabilities */
		} else {
			printf("\nNo reasonable trigger mode available for this instrument\n");
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}
		if (rv != inst_ok) {
			printf("\nSetting trigger mode failed with error :'%s' (%s)\n",
	       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
			it->del(it);
			if (pfname != NULL)
				free(pfname);
			return -1;
		}

		/* Set so that return or any other key triggers, */
		/* but retain our abort keys */
		inst_set_uih(0x00, 0xff, DUIH_TRIG);
		inst_set_uih('f', 'f',   DUIH_CMND);
		inst_set_uih('F', 'F',   DUIH_CMND);
		inst_set_uih('b', 'b',   DUIH_CMND);
		inst_set_uih('B', 'B',   DUIH_CMND);
		inst_set_uih('n', 'n',   DUIH_CMND);
		inst_set_uih('N', 'N',   DUIH_CMND);
		inst_set_uih('g', 'g',   DUIH_CMND);
		inst_set_uih('G', 'G',   DUIH_CMND);
		inst_set_uih('d', 'd',   DUIH_CMND);
		inst_set_uih('D', 'D',   DUIH_CMND);
		inst_set_uih('q', 'q',   DUIH_ABORT);
		inst_set_uih('Q', 'Q',   DUIH_ABORT);
		inst_set_uih(0x03, 0x03, DUIH_ABORT);		/* ^c */
		inst_set_uih(0x1b, 0x1b, DUIH_ABORT);		/* Esc */
		/* CHROMIQ_EXT: 'k'/'K' calibrate, on the engine only. Stock strip mode
		 * has no calibrate key -- an unregistered key there is a TRIGGER and
		 * starts a read -- so this stays out of it and stock stays
		 * byte-identical. Registered as CMND so it is never read as a
		 * trigger and never falls into the 'd' branch below. */
		if (cq_json) {
			inst_set_uih('k', 'k', DUIH_CMND);
			inst_set_uih('K', 'K', DUIH_CMND);
			/* CHROMIQ_EXT: 'm', a file_as command (Knut #182 6102031563).
			 * Only ever produced by cq_uicallback from that command. */
			inst_set_uih('m', 'm', DUIH_CMND);
			/* CHROMIQ_EXT: 'u', turn a strip round ({"cmd":"turn"}, R2,
			 * 4.3.39). Only ever produced by cq_uicallback from that
			 * command. */
			inst_set_uih('u', 'u', DUIH_CMND);
			/* CHROMIQ_EXT: 'h', hold here ({"cmd":"hold"}, 2026-10-23).
			 * Only ever produced by cq_uicallback from that command. */
			inst_set_uih('h', 'h', DUIH_CMND);
		}
		cq_gestures_for_session(it, uswitch, "strip");	/* CHROMIQ_EXT */

		/* Allocate space for values from a pass/strip */
		if ((vals = (ipatch *)calloc(sizeof(ipatch), (stipa+nextrap))) == NULL)
			error("Malloc failed!");

		/* Until we're done reading rows */
		incflag = 0;

		/* Skip to next unread if first has been read */
		if (pis[0] != 0 && scols[0]->rr != 0)
			incflag = 2;

		/* Until we're done reading patches */
		for (oroi = stix = pai = 0; pis[0] != 0;) {
			char *nn = NULL;	/* Pass name */
			int guide;
			chcol **scb;
			int boff = 0;			/* Best offset */
			int bdir = 0;			/* Best overall direction */
			int done = 0;			/* nz if there are no unread rows */

//printf("\n~1 incflag = %d, oroi %d, pai %d, stix %d\n", incflag, oroi, pai, stix);

			/* Increment or decrement to the next row */
			if (incflag > 0) {
				int s_oroi = oroi;

				/* Increment 1 or we get to an unread pass */
				for (;;) {
					oroi++;
					if ((oroi * stipa) >= npat
					 || ++pai >= pis[stix]) {		/* Carry to next strip */
						if ((oroi * stipa) >= npat
						 || pis[++stix] == 0) {		/* Circle back to first strip & row */ 
							stix = 0;
							oroi = 0;
						}
						pai = 0;
					}
//printf("~1 stix = %d, pis[stix] = %d, oroi = %d, rr %d\n",stix, pis[stix],oroi,scols[oroi * stipa]->rr);
					// Note we aren't protecting agains a bodgy pis[] value
					if (incflag == 1 || oroi == s_oroi || scols[oroi * stipa]->rr == 0)
						break;
				}

			/* Decrement the row */
			} else if (incflag < 0) {
				oroi--;
				if (--pai < 0) {			/* Carry */
					if (--stix < 0) {		/* Carry */
						for (oroi = stix = 0; pis[stix] != 0; stix++) {
							oroi += pis[stix];
						}
						stix--;
						oroi--;
					}
					pai = pis[stix]-1;
				}
			}
			incflag = 0;

			/* See if there are any unread patches */
			for (done = i = 0; i < npat; i += stipa) {
				if (scols[i]->rr == 0)
					break;					/* At least one patch read */
			}
			if (i >= npat)
				done = 1;
			
//printf("~1 oroi %d, pai %d, stix %d pis[stix] %d, rr = %d\n", oroi, pai, stix, pis[stix],scols[oroi * stipa]->rr);
			/* Convert overall pass number index into alpha label */
			if (nn != NULL)
				free(nn);
			nn = paix->aix(paix, oroi);

			guide = (pis[stix] - pai) * 5;		/* Mechanical guide offset */

			for (;;) {	/* Until we give up reading this row */

				/* Read a strip pass */
				printf("\nReady to read strip pass %s%s\n",nn, done ? " (!! ALL ROWS READ !!)" : scols[oroi * stipa]->rr ? " (This row has been read)" : "" );
				printf("Press 'f' to move forward, 'b' to move back, 'n' for next unread,\n");
				printf(" 'd' when done, Esc or 'q' to quit without saving.\n");
				if (cq_json)	/* CHROMIQ_EXT: the engine's calibrate key */
					printf(" 'k' to calibrate the instrument before the next strip.\n");
				/* CHROMIQ_EXT: typed counterpart of the menu prompt. A hold
				 * asked for at an earlier strip is forgotten first: the GUI
				 * asks again, for this strip, when it sees this event. */
				if (cq_json)
					cq_hold_clear();
				cq_emit_raw("{\"event\":\"strip_ready\",\"strip\":\"%s\","
				            "\"read\":%s,\"all_done\":%s}",
				            nn, scols[oroi * stipa]->rr ? "true" : "false",
				            done ? "true" : "false");
				
				if (uswitch == 1) {
					printf("Trigger instrument switch to start reading.%s",fl_end);
				} else if (uswitch == 2) {
					printf("Trigger instrument switch or any other key to start:%s",fl_end);
				} else {
					printf("Press any other key to start:%s",fl_end);
				}
				do_fflush();
				cq_dd_rlog_flush();		/* CHROMIQ_EXT 4.3.134: the strip before, for the log */
				cq_strip_light_flush();	/* CHROMIQ_EXT 4.3.148: the same for a refused strip's light */
				/* CHROMIQ_EXT: a requested calibration may start only while
				 * the instrument waits here for the next strip. */
				if (cq_json)
					cq_cal_gate_set(1);
				cq_press_listen(0);		/* CHROMIQ_EXT: a fresh group */
				cq_lights_prompt();		/* CHROMIQ_EXT: lights (Beta) */
				if ((cq_dd_this_strip = cq_dd.on && cq_cond_live())) {	/* CHROMIQ_EXT: i1Pro 2 dual scan, pass 1 of 2 */
					/* 4.3.49: after a calibration that cannot give M1 / M2 the
					 * strip is a plain lamp scan: no ruler stream, so no second
					 * pass is due (cq_dd_strip asks for a new calibration) */
					if ((cq_dd.uncal = cq_dd_fits(1, 0)) == NULL)
						i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_LAMP);
					else
						i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
				} else
					cq_ruler_arm(1);		/* CHROMIQ_EXT: ruler check (Beta) */
				cq_cond_arm(1);			/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
				cq_usbwatch_begin();	/* CHROMIQ_EXT 4.3.36: a reading begins */
				cq_dd.can_keep = 0;		/* CHROMIQ_EXT 2026-12-28 */
				cq_ruler_said = 0;
				cq_strip_light_arm(cq_json);	/* CHROMIQ_EXT 4.3.148: a copy of its light */
				rv = it->read_strip(it, "STRIP", stipa+nextrap, nn, guide, plen, glen, tlen, vals);
				cq_strip_light_arm(0);
				sl_rv = rv;
				/* CHROMIQ_EXT (2026-12-31): pass 1 is looked at before pass 2 is asked
				 * for (the replay instrument says it too, for the tests) */
				if (rv == inst_ok && ((cq_dd_this_strip && cq_dd.uncal == NULL)
				  || (cq_cond_replay && cq_cond_dual && cq_cond_live()))) {
					cq_pass_one_check(vals, stipa+nextrap, skipp, scols, totpa, stipa, oroi, nn,
					                  paix, rand, disbidi, cap2, it->dtype, accurate_expd,
					                  emit_warnings);
					if (cq_cond_replay && cq_replay_pass_one())	/* a test holds pass 2 back */
						rv = it->read_strip(it, "STRIP", stipa+nextrap, nn, guide, plen, glen,
						                    tlen, vals);
				}
				if (cq_dd_this_strip)	/* CHROMIQ_EXT: i1Pro 2 dual scan, pass 2 of 2 */
					cq_dd_strip(it, nn, &rv, stipa+nextrap, guide, plen, glen, tlen);
				else if (rv == inst_ok && cq_cond_dual && cq_cond_live()
				      && cq_replay_not_lined_up()) {	/* CHROMIQ_EXT: the replay's own refusal */
					cq_dd.can_keep = 1;
					rv = inst_misread;
				}
				cq_margin_set(vals, stipa+nextrap, scols, stipa, totpa, npat, oroi,
				              skipp != 0 || nextrap != 0);	/* CHROMIQ_EXT: margin tolerance (Beta) */
				if (!cq_dd_this_strip)	/* a dual strip was armed for the dual scan, never for the ruler check */
					cq_ruler_after_strip(nn, &rv);	/* CHROMIQ_EXT: ruler check (Beta); may rescue (margin tolerance) */
				cq_strip_light_keep(it, nn, sl_rv, rv);	/* CHROMIQ_EXT 4.3.148 */
				cq_cond_after_read(rv, stipa+nextrap);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
				cq_cond_arm(0);
				if (cq_json)
					cq_cal_gate_set(0);
				/* CHROMIQ_EXT: button gestures. How long the scan took from
				 * its trigger; only a misread is ever looked at again. */
				cq_scan_ms = cq_press_trigger_age_ms();
				if ((rv & inst_mask) != inst_misread)
					cq_press_listen(0);
			cq_dd_kept:		/* CHROMIQ_EXT 2026-12-28: "keep M0 only for this strip" comes back here */
				if (rv != inst_ok
				 && (rv & inst_mask) != inst_user_trig) {

#ifdef DEBUG
					printf("read_strip returned '%s' (%s)\n",
				       it->inst_interp_error(it, rv), it->interp_error(it, rv));
#endif /* DEBUG */
					/* Deal with user abort or command */
					if ((rv & inst_mask) == inst_user_abort) {
						int keyc = inst_get_uih_char();

						/* Deal with a command */
						if (keyc & DUIH_CMND) {
							ch = keyc & 0xff;

							printf("\n");
							if (ch == 'f' || ch == 'F') {
								incflag = 1;
								break;
							} else if (ch == 'b' || ch == 'B') {
								incflag = -1;
								break;
							} else if (ch == 'n' || ch == 'N') {
								incflag = 2;
								break;
							} else if (ch == 'g' || ch == 'G') {
								/* CHROMIQ_EXT: direct jump to a named strip.
								 * ('g' has always been a registered command
								 * key in strip mode — upstream just never
								 * handled it here, so it fell through to
								 * the 'd' branch.) In JSON mode the target
								 * arrives with the goto command; without
								 * one the key is ignored. */
								int ti_;
								int found = -1;
								/* Whether the jump lands or the label is
								 * unknown: no reading happened, so never
								 * fall into the transfer block. */
								cq_jumped = 1;
								if (cq_goto_target[0] != '\0') {
									for (ti_ = 0; ti_ < totpa; ti_++) {
										char *cand = paix->aix(paix, ti_);
										if (cand != NULL) {
											if (strcmp(cand, cq_goto_target) == 0) {
												free(cand);
												found = ti_;
												break;
											}
											free(cand);
										}
									}
									cq_goto_target[0] = '\0';
								}
								if (found >= 0) {
									int acc = 0;
									oroi = found;
									for (stix = 0; pis[stix] != 0
									     && acc + pis[stix] <= oroi; stix++)
										acc += pis[stix];
									pai = oroi - acc;
									incflag = 0;
								}
								break;
							} else if (cq_json && ch == 'm') {
								/* CHROMIQ_EXT (Knut #182 6102031563): "I read
								 * strip B". The reading filed under strip
								 * cq_file_from was strip cq_file_to: it is
								 * moved there (it replaces that strip's
								 * reading, spectra included), the strip it
								 * came off is unread again, and the reader
								 * goes to it, the strip that was due. No
								 * reading happened here. */
								int fr = cq_strip_row(paix, totpa, cq_file_from);
								int to = cq_strip_row(paix, totpa, cq_file_to);
								cq_jumped = 1;
								if (fr >= 0 && to >= 0 && fr != to
								 && cq_row_read(scols, stipa, fr)) {
									int acc = 0;
									cq_move_row(scols, stipa, fr, to);
									/* k85: the direction, decided again
									 * against B (see cq_orient_moved_row). */
									cq_orient_moved_row(scols, stipa, to,
									    (cap2 & inst2_bidi_scan)
									    && (((rand && disbidi == 0) || disbidi == 2)
									        || (!rand && disbidi == 0 && cq_bidi_ok(to))));
									/* 2026-10-21: the strip the swipe came
									 * off gets back the reading it had
									 * before the swipe, when the GUI asks
									 * for it (that reading was valid); else
									 * it is unread, as before. */
									{
										int back = cq_file_keep
										    && cq_restore_row(scols, stipa, npat, fr);
										cq_forget_row(fr);
										cq_forget_row(to);
										cq_emit_strip_filed_as(&scols[to * stipa],
										    stipa, cq_file_to, cq_file_from,
										    back ? &scols[fr * stipa] : NULL);
									}
									cq_write_ti3_atomic();
									oroi = fr;
									for (stix = 0; pis[stix] != 0
									     && acc + pis[stix] <= oroi; stix++)
										acc += pis[stix];
									pai = oroi - acc;
									incflag = 0;
								} else {
									cq_emit_raw("{\"event\":\"file_as_refused\","
									            "\"strip\":\"%s\",\"as\":\"%s\"}",
									            cq_file_from, cq_file_to);
								}
								cq_file_from[0] = cq_file_to[0] = '\0';
								cq_file_keep = 0;
								break;
							} else if (cq_json && ch == 'u') {
								/* CHROMIQ_EXT (R2, 4.3.39): "Turn this strip
								 * round", the person's answer to the
								 * back-to-front question. The readings filed
								 * under cq_turn_strip are reversed in place
								 * (spectra included) and saved; the reader
								 * stays on the strip it was on. A strip with
								 * nothing read is refused. No reading
								 * happened here, nothing goes to the
								 * instrument. */
								int tr_ = cq_strip_row(paix, totpa, cq_turn_strip);
								cq_jumped = 1;
								if (tr_ >= 0 && cq_row_read(scols, stipa, tr_)) {
									cq_flip_row(scols, stipa, tr_);
									cq_emit_strip_turned(&scols[tr_ * stipa],
									    stipa, cq_turn_strip);
									cq_write_ti3_atomic();
								} else {
									cq_emit_raw("{\"event\":\"turn_refused\","
									            "\"strip\":\"%s\"}", cq_turn_strip);
								}
								cq_turn_strip[0] = '\0';
								incflag = 0;
								break;
							} else if (cq_json && ch == 'h') {
								/* CHROMIQ_EXT (agent 30, 2026-10-23): hold
								 * HERE, without a reading. The GUI asks for it
								 * while the window that finishes the
								 * measurement is open ("All Strips Read"), so
								 * a press of the instrument's button cannot
								 * start a reading of this strip behind it. The
								 * same hold as after a strip (switch gate
								 * open, a press only reported); resume offers
								 * this strip again, the moves move from it,
								 * and anything else (done, quit, a calibration
								 * request) is left for this menu. */
								char glab[16] = "";
								int hk;
								cq_emit_raw("{\"event\":\"held\",\"strip\":\"%s\","
								            "\"button\":%s,\"here\":true}", nn,
								            cq_button_retry_ok(it, uswitch) ? "true" : "false");
								cq_switch_gate_set(1);
								hk = cq_hold_wait(glab, sizeof(glab));
								cq_switch_gate_set(0);
								if (hk == 'f') {
									incflag = 1;
									break;
								} else if (hk == 'b') {
									incflag = -1;
									break;
								} else if (hk == 'n') {
									incflag = 2;
									break;
								} else if (hk == CQ_KEY_GOTO) {
									int found = cq_strip_row(paix, totpa, glab);
									cq_jumped = 1;
									if (found >= 0) {
										int acc = 0;
										oroi = found;
										for (stix = 0; pis[stix] != 0
										     && acc + pis[stix] <= oroi; stix++)
											acc += pis[stix];
										pai = oroi - acc;
										incflag = 0;
									}
									break;
								}
								continue;	/* resume, or a command for this menu */
							} else if (cq_json && (ch == 'k' || ch == 'K')) {
								/* CHROMIQ_EXT: calibrate between strips, then
								 * the SAME strip is offered again. Ahead of
								 * the 'd' branch, or it would ask "Done?". */
								if (cq_requested_calibration(it) != 0) {
									if (nn != NULL) free(nn);
									free(vals);
									it->del(it);
									if (pfname != NULL)
										free(pfname);
									return -1;
								}
								continue;
							} else {	/* Assume 'd' or 'D' */

								/* See if there are any unread patches */
								for (done = i = 0; i < npat; i += stipa) {
									if (scols[i]->rr == 0)
										break;					/* At least one patch read */
								}
								if (i >= npat)
									done = 1;
				
								if (done) {
									incflag = -2;
									break;
								}

								/* Not all rows have been read */
								if (!cq_json)
									empty_con_chars();
								printf("\nDone ? - At least one unread patch (%s, %s), Are you sure [y/n]: %s",
								       scols[i]->id, scols[i]->loc, fl_end);
								do_fflush();
								cq_emit_raw("{\"event\":\"unread_confirm\","
								            "\"id\":\"%s\",\"loc\":\"%s\"}",
								            scols[i]->id, scols[i]->loc);
								ch = cq_json ? cq_wait_char() : next_con_char();
								printf("\n");
								if (ch == 'y' || ch == 'Y') {
									incflag = -2;
									break;
								}
								continue;
							}

						/* Deal with a user abort */
						} else if (keyc & DUIH_ABORT) {
							if (cq_dd_must_end) {
								/* CHROMIQ_EXT (4.3.72): the press never came and
								 * the ruler stream is open: end here, as the
								 * second 'q' of Save and stop would */
								printf("\n\nStrip read stopped: the instrument needs a replug\n");
								cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
								cq_emit_simple("aborted");
								if (nn != NULL) free(nn);
								free(vals);
								it->del(it);
								if (pfname != NULL)
									free(pfname);
								return -1;
							}
							if (!cq_json)
								empty_con_chars();
							printf("\n\nStrip read stopped at user request!\n");
							printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end);
							do_fflush();
							cq_emit_simple("strip_interrupted");
							ch = cq_json ? cq_wait_char() : next_con_char();
							if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
								printf("\n");
								cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
								cq_emit_simple("aborted");
								if (nn != NULL) free(nn);
								free(vals);
								it->del(it);
								if (pfname != NULL)
									free(pfname);
								return -1;
							}
							printf("\n");
							continue;
						}

					/* Deal with needs calibration */
					} else if ((rv & inst_mask) == inst_needs_cal) {
						inst_code ev;

						if (cap2 & inst2_no_feedback)
							bad_beep();
						printf("\nStrip read failed because instruments needs calibration\n");
						cq_emit_error("needs_cal", "");
						ev = cq_json
						   ? cq_handle_calibrate(it, inst_calt_needed, inst_calc_none, 0)
						   : inst_handle_calibrate(it, inst_calt_needed, inst_calc_none, NULL, NULL, 0);
						if (ev != inst_ok) {	/* Abort or fatal error */
							cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
							cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						continue;

					/* Deal with a bad sensor position */
					} else if ((rv & inst_mask) == inst_wrong_config) {
						printf("\n\nSpot read failed due to the sensor being in the wrong position\n(%s)\n",it->interp_error(it, rv));
						continue;

					/* Deal with a misread */
					} else if ((rv & inst_mask) == inst_misread) {
						/* CHROMIQ_EXT: button gestures. A quick tap at a
						 * waiting strip starts a scan that ends too short.
						 * If more presses follow it, each within the wait,
						 * the taps were a double or triple press: nothing
						 * was read, so nothing is reported as a failure,
						 * the .ti3 and the strip are untouched, and the GUI
						 * is told instead. One press alone (or a group with
						 * no action) goes on below exactly as before, only
						 * after the wait. A scan longer than
						 * CQ_GESTURE_MAX_SCAN_MS is a real attempt and is
						 * never waited on. */
						if (cq_gesture_active()) {
							int gk = 0, gaps[16];
							if (cq_scan_ms >= 0.0
							 && cq_scan_ms <= CQ_GESTURE_MAX_SCAN_MS)
								gk = cq_press_wait_group(gaps, 16);
							cq_press_listen(0);
							if (cq_gesture_counts_for(gk)) {
								char glab[16] = "";
								int hk = cq_gesture_hold("strip", nn, gk, gaps,
								                         glab, sizeof(glab));
								if (hk == 'f') {
									incflag = 1;
									break;
								} else if (hk == 'b') {
									incflag = -1;
									break;
								} else if (hk == 'n') {
									incflag = 2;
									break;
								} else if (hk == CQ_KEY_GOTO) {
									int found = cq_strip_row(paix, totpa, glab);
									cq_jumped = 1;
									if (found >= 0) {
										int acc = 0;
										oroi = found;
										for (stix = 0; pis[stix] != 0
										     && acc + pis[stix] <= oroi; stix++)
											acc += pis[stix];
										pai = oroi - acc;
										incflag = 0;
									}
									break;
								}
								continue;	/* resume (this strip again), or a command for the menu */
							}
						}
						if (cap2 & inst2_no_feedback)
							bad_beep();
						if (!cq_json)
							empty_con_chars();
						cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
						printf("\nStrip read failed due to misread (%s)\n",it->interp_error(it, rv));
						printf("Hit Esc to give up, any other key to retry%s:",fl_end); do_fflush();
						/* CHROMIQ_EXT B1: the event says whether this
						 * instrument's button can answer the window, and the
						 * gate lets a press through only while we wait here. */
						if (cq_json) {
							char esc_[512];
							cq_json_escape(esc_, sizeof(esc_), it->interp_error(it, rv));
							cq_keep_m0_asked = 0;	/* 2026-12-28: only an answer to THIS prompt */
							cq_emit_raw("{\"event\":\"error\",\"kind\":\"misread\","
							            "\"detail\":\"%s\",\"button_retry\":%s}", esc_,
							            cq_button_retry_ok(it, uswitch) ? "true" : "false");
							cq_switch_gate_set(1);
						}
						ch = cq_json ? cq_wait_char() : next_con_char();
						if (cq_json)
							cq_switch_gate_set(0);
						/* CHROMIQ_EXT 2026-12-28: {"cmd":"keep_m0"} after a UV pass
						 * that could not be lined up: the lamp pass was good, so
						 * the strip goes on as read, with M0 only. Any other
						 * refusal takes the command as Retry. */
						if (cq_json && ch == 'r' && cq_keep_m0_asked && cq_dd.can_keep) {
							cq_dd.can_keep = 0;
							cq_dd.keep_m0 = 1;
							cq_emit_raw("{\"event\":\"dual_strip_m0\",\"strip\":\"%s\"}", nn);
							rv = inst_ok;
							goto cq_dd_kept;
						}
						if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
							cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						printf("\n");
						continue;

					/* Deal with a communications error */
					} else if ((rv & inst_mask) == inst_coms_fail) {
						if (cap2 & inst2_no_feedback)
							bad_beep();
						if (!cq_json)
							empty_con_chars();
						printf("\nStrip read failed due to communication problem.\n");
						printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
						/* CHROMIQ_EXT: the readings survive a dead
						 * instrument — written BEFORE asking what to do,
						 * so even a killed GUI can resume later. */
						cq_write_ti3_atomic();
						cq_emit_coms_error(it, rv);	/* 4.3.36: + which step */
						ch = cq_json ? cq_wait_char() : next_con_char();
						if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						printf("\n");
						if ((it->icom->port_type(it->icom) & icomt_serial)
						 && !(it->icom->port_attr(it->icom) & icomt_fastserial)) {
							/* Allow retrying at a lower baud rate */
							int tt = it->last_scomerr(it);
							if (tt & (ICOM_BRK | ICOM_FER | ICOM_PER | ICOM_OER)) {
								if (br == baud_57600) br = baud_38400;
								else if (br == baud_38400) br = baud_9600;
								else if (br == baud_9600) br = baud_4800;
								else if (br == baud_9600) br = baud_4800;
								else if (br == baud_2400) br = baud_1200;
								else br = baud_1200;
							}
							if ((rv = it->init_coms(it, br, fc, 15.0)) != inst_ok) {
#ifdef DEBUG
								printf("init_coms returned '%s' (%s)\n",
							       it->inst_interp_error(it, rv), it->interp_error(it, rv));
#endif /* DEBUG */
								if (nn != NULL) free(nn);
								free(vals);
								it->del(it);
								if (pfname != NULL)
									free(pfname);
								return -1;
							}
						}
						continue;

					/* Some other error. Treat it as fatal */
					} else {
						if (cap2 & inst2_no_feedback)
							bad_beep();
						cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
						printf("\nStrip read failed due unexpected error :'%s' (%s)\n",
				       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
						printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
						/* CHROMIQ_EXT (4.3.72, helper 2026-11-29a): in JSON mode the
						 * answer comes from the command channel, as at every other
						 * prompt of this loop. This one read the console, which is
						 * not the app's pipe: no quit ever reached it, and a tester's
						 * helper had to be killed after "Hardware Failure (Read less
						 * bytes ...)". The readings are written first, as for a lost
						 * connection, and the app is told (the generic read error,
						 * whose window answers Retry or Give Up). */
						if (cq_json) {
							cq_write_ti3_atomic();
							cq_emit_error("read_error", it->interp_error(it, rv));
						}
						if ((ch = cq_json ? cq_wait_char() : next_con_char()) == 0x1b
						 || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							if (cq_json)
								cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						printf("\n");
						continue;
					}

				/* Successfully read the strip */
				/* See which expected row best correlates with the one we've read. */
				/* Figure out if there is an "off by one" error for a DTP51 */
				} else {
					int boroi = -1;			/* Best overall row index */

					double bcorr = 1e9;		/* Best correlation value */
					double werror = 0.0;	/* Worst case error in best correlation strip */

					double xbcorr = 1e9;	/* Expected pass correlation value */
					int xboff;				/* Expected pass best offset */
					int xbdir;				/* Expected pass overall pass direction */
					double xwerror = 0.0;	/* Expected pass worst patcch error */

					/* CHROMIQ_EXT (2026-12-31): the search itself is cq_fit_strip, so the
					 * check right after pass 1 of a dual strip asks the same one */
					cq_fit fit;
					cq_fit_strip(&fit, vals, skipp, scols, totpa, stipa, oroi, rand, disbidi,
					             cap2, it->dtype);
					boroi = fit.boroi; bcorr = fit.bcorr; werror = fit.werror;
					boff = fit.boff; bdir = fit.bdir;
					xbcorr = fit.xbcorr; xboff = fit.xboff; xbdir = fit.xbdir;
					xwerror = fit.xwerror; n = fit.n;


					/* CHROMIQ_EXT: capture recognition figures for the
					 * strip_read event (emitted after transfer, where
					 * these locals are out of scope). */
					cq_last_bcorr  = bcorr;
					cq_last_xbcorr = xbcorr;
					cq_last_werror = xwerror;

					/* CHROMIQ_EXT (F7-R): the wrong-strip check also runs on
					 * fixed-order charts when this row's identity is
					 * verifiable — upstream skips it entirely for rand==0,
					 * silently booking a wrong swipe under the expected row. */
					if (cq_seems_other_strip(&fit, oroi, rand, accurate_expd, emit_warnings)) {
						char *mm = NULL;
						mm = paix->aix(paix, boroi);
#ifdef DEBUG
						printf("Strip pass %s (%d) seems to have a better correlation that strip %s (%d)\n",
						mm, boroi, nn, oroi);
#endif
						if (cap2 & inst2_no_feedback)
							bad_beep();
						if (!cq_json)
							empty_con_chars();
						cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
						printf("\n(Warning) Seem to have read strip pass %s rather than %s!\n",mm,nn);
						printf("Hit Return to use it anyway, any other key to retry, Esc or 'q' to give up:%s",fl_end); do_fflush();
						cq_emit_raw("{\"event\":\"strip_warning\",\"kind\":\"wrong_strip\","
						            "\"read\":\"%s\",\"expected\":\"%s\"}", mm, nn);
						free(mm);
						ch = cq_json ? cq_wait_char() : next_con_char();
						if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
							cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						if (ch != 0x0d && ch != 0x0a) { 			/* !(CR or LF) */
							printf("\n");
							continue;		/* Try again */
						}
						printf("\n");

						/* Switch to state for expected strip */
						bcorr = xbcorr;
						boff = xboff;
						bdir = xbdir;
						werror = xwerror;
					}
					/* CHROMIQ_EXT (R1, 4.3.39, jctay 150222/150236): on a
					 * FIXED-ORDER chart a reading is always filed under the
					 * expected row oroi. When no wrong-strip prompt switched
					 * to that row's own fit above (-S, or a row too like
					 * another to be checked), upstream still filed it with
					 * the direction / DTP51 offset of the best row OVERALL:
					 * a strip that fits another row turned round slightly
					 * better than its own row forward (strip 9 vs row 13
					 * reversed, 40.0 vs 42.6) went in back to front on every
					 * pass. File it with oroi's own best fit, exactly as the
					 * "use it anyway" answer does. When boroi == oroi the
					 * values are equal already, so nothing else changes.
					 * Only when both directions were tried and the row's own
					 * fit says which way round CLEARLY: turned the other way it
					 * must fit at least twice as badly (CQ_OWN_DIR_RATIO, the
					 * same 0.5 as the Measure tab's back-to-front check,
					 * slipped_strip.REV_RATIO; strip 9: 42.6 vs 110.1). On a
					 * print so far off its design that the row cannot tell its
					 * own direction, upstream's choice stands: measured on 35%
					 * per-channel noise, the guard is what keeps a reading
					 * that is filed the right way today from being turned.
					 * Randomised charts keep upstream's behaviour. */
					/* CHROMIQ_EXT (4.3.129): the check is on, another row
					 * fits a little better, and it did not ask: the strip is
					 * the expected one, so it is filed the way round and with
					 * the figures of its OWN row. Upstream's figures are the
					 * other row's, back to front in half of these cases (981
					 * real prints: the own row was right in all shuffled
					 * ones). */
					if (cq_files_as_own(&fit, oroi, rand)) {
						bcorr = xbcorr;
						boff = xboff;
						bdir = xbdir;
						werror = xwerror;
					}
					/* Arbitrary threshold. Good seems about 15-35, bad 95-130 */
					/* CHROMIQ_EXT (4.3.129): and the strip as a whole far off
					 * (CQ_WERR_MEAN). With the wrong strip check's own switch
					 * given, always the figures of the strip asked for: with
					 * that check off, the best row's would hide a wrong one. */
					if (cq_wrong_strip >= 0) {
						bcorr = xbcorr;
						werror = xwerror;
					}
					if (emit_warnings != 0 && ((accurate_expd != 0 && werror >= ACC_WERR_TH)
					                          || (werror >= WERR_TH && bcorr >= CQ_WERR_MEAN))) {
#ifdef DEBUG
						printf("(Warning) Patch error %f (>35 not good, >75 bad)\n",werror);
#endif
						if (cap2 & inst2_no_feedback)
							bad_beep();
						if (!cq_json)
							empty_con_chars();
						cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
						printf("\nThere is at least one patch with an very unexpected response! (DeltaE %f)\n",werror);
						printf("Hit Return to use it anyway, any other key to retry, Esc or  'q' to give up:%s",fl_end); do_fflush();
						cq_emit_raw("{\"event\":\"strip_warning\",\"kind\":\"unexpected_response\","
						            "\"worst_de\":%.2f}", werror);
						ch = cq_json ? cq_wait_char() : next_con_char();
						if (ch == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							cq_write_ti3_atomic();	/* CHROMIQ_EXT: never lose readings */
							cq_emit_simple("aborted");
							if (nn != NULL) free(nn);
							free(vals);
							it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						if (ch != 0x0d && ch != 0x0a) { 			/* !Cr */
							printf("\n");
							continue;
						}
						printf("\n");
						break;
					}

					/* Must be OK - save the readings */
					if (cap2 & inst2_no_feedback)
						good_beep();
					printf(" Strip read OK");
					if (boff != 0)
						printf(" (DTP51 offset fix of %d applied)",boff);
					if (bdir != 0)
						printf(" (Strip read in reverse direction)");
					printf("\n");
					break;		/* Break out of retry loop */
				}
			}

			/* Save the strip values so that they are returned. */
			if (nn != NULL)		/* Finished with strip alpha index */
				free(nn);
			nn = NULL;

			/* If we're done */
			if (incflag == -2)
				break;

			/* If we are moving row, rather than having read one. */
			/* (CHROMIQ_EXT: a direct jump also lands here without a
			 *  reading — cq_jumped keeps it out of the transfer block.) */
			if (incflag != 0 || cq_jumped) {
				cq_jumped = 0;
				continue;
			}

			/* CHROMIQ_EXT (2026-10-21): what this swipe replaces, for a
			 * later "I read strip B" that moves it off this strip. */
			if (cq_json)
				cq_remember_row(scols, stipa, npat, oroi);

			/* Transfer the values (including DTP51 offset) */
			scb = &scols[oroi * stipa];
			for (n = 0, i = 0; i < stipa; i++, n++) {
				int ix = i+skipp+boff;
				if (bdir != 0)
					ix = stipa - 1 - ix;

				/* Copy XYZ */
				if (vals[ix].XYZ_v == 0)
					error("Instrument didn't return XYZ value");
				for (j = 0; j < 3; j++)
					scb[i]->XYZ[j] = vals[ix].XYZ[j];

				/* Copy spectral */
				if (vals[ix].sp.spec_n > 0) {
					scb[i]->sp = vals[ix].sp;
				}
				scb[i]->rr = 1;		/* Has been read */
				cq_cond_file(scb[i], ix);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
			}

			/* CHROMIQ_EXT (#50): opt-in misalignment safety net. Warn the GUI
			 * when a small shift would fit this strip dramatically better — a
			 * likely one-off misread (the reader locked the grid a patch off).
			 * Off unless --safenet. Worked out BEFORE the strip_read event
			 * and carried in it ("misaligned": the offset, 0 = none), so the
			 * GUI knows while it judges the patches that this reading must
			 * not confirm anything (#210: a re-read repeating the same slip
			 * agreed with itself and was marked confirmed). The separate
			 * strip_misaligned event still follows, for the question. */
			{
				double base_de = 0.0, best_de = 0.0;
				int flipped = 0, mis = 0;
				char *snn = paix->aix(paix, oroi);
				if (cq_safenet)
					mis = cq_detect_misalign(vals, stipa + nextrap, scb, stipa,
					                         skipp, boff, bdir, &base_de, &best_de,
					                         &flipped);
				/* CHROMIQ_EXT: per-patch data + confidence for the GUI, then
				 * the accepted strip goes straight to disk. */
				cq_lights_owe_strip();	/* CHROMIQ_EXT: ChromIQ gives its result */
				cq_emit_strip_read(scb, stipa, snn != NULL ? snn : "?",
				                   bdir, cq_last_bcorr, cq_last_xbcorr,
				                   cq_last_werror, rand || cq_elig(oroi), mis);
				if (mis != 0) {
					cq_emit_raw("{\"event\":\"strip_misaligned\",\"strip\":\"%s\","
					            "\"offset\":%d,\"base_de\":%.2f,\"best_de\":%.2f,"
					            "\"other_direction\":%s}",
					            snn != NULL ? snn : "?", mis, base_de, best_de,
					            flipped ? "true" : "false");
				}
				if (snn != NULL)
					free(snn);
			}
			cq_write_ti3_atomic();

			/* CHROMIQ_EXT (jctay 149802, Basti 2026-10-23): the pause between
			 * pages. The GUI asked to hold after this strip, so the next one
			 * is NOT armed: the reader waits here, outside any scan, and a
			 * press of the instrument's button is only reported (the switch
			 * gate), never counted as the start of a strip. The moves are
			 * made from the strip just read; anything else is left for the
			 * strip menu (cq_hold_wait). */
			if (cq_json) {
				char *hn = paix->aix(paix, oroi);
				if (hn != NULL && cq_hold_matches(hn)) {
					char glab[16] = "";
					int hk;
					/* No prose line: the GUI decides whether this is a pause
					 * the user sees, and most holds are let go at once. */
					cq_emit_raw("{\"event\":\"held\",\"strip\":\"%s\",\"button\":%s}",
					            hn, cq_button_retry_ok(it, uswitch) ? "true" : "false");
					cq_switch_gate_set(1);
					hk = cq_hold_wait(glab, sizeof(glab));
					cq_switch_gate_set(0);
					free(hn);
					if (hk == 'f') {
						incflag = 1;
					} else if (hk == 'b') {
						incflag = -1;
					} else if (hk == CQ_KEY_GOTO) {
						int found = cq_strip_row(paix, totpa, glab);
						if (found >= 0) {
							int acc = 0;
							oroi = found;
							for (stix = 0; pis[stix] != 0
							     && acc + pis[stix] <= oroi; stix++)
								acc += pis[stix];
							pai = oroi - acc;
							incflag = 0;
						} else {
							incflag = 2;
						}
					} else {	/* resume, next unread, or a command for the menu */
						incflag = 2;
					}
					continue;
				}
				if (hn != NULL)
					free(hn);
			}

			incflag = 2;		/* Skip to next unread */


		}		/* Go around to read another row */
		free(vals);

	/* -------------------------------------------------- */
	/* Spot mode. This will be used if xtern != 0 */
	} else {
		int pix = 0;
		int uswitch = 0;		/* nz if switch can be used */
		int incflag = 0;		/* 0 = no change, 1 = increment, 2 = inc by 10, */
								/* 3 = inc next unread, -1 = decrement, -2 = dec by 10 */
								/* 4 = goto specific patch */
		inst_opt_type omode;	/* The option mode used */
		ipatch val;

		if (xtern == 0) {	/* Instrument patch by patch */

			/* Do any needed calibration before the user places the instrument on a desired spot */
			/* CHROMIQ_EXT: -N is honoured here as well — see the matching
			 * comment in strip mode. This is the path Knut reported: with
			 * patch-by-patch on, "Skip initial calibration" was overruled by
			 * this check before the first patch was ever read. */
			if (nocal == 0 && (it->needs_calibration(it) & inst_calt_n_dfrble_mask)) {
				/* CHROMIQ_EXT: in JSON mode calibration prompts become cal_*
				 * events answered by commands — the console is a pipe here, so
				 * stock inst_handle_calibrate would hang on next_con_char. */
				rv = cq_json
				   ? cq_handle_calibrate(it, inst_calt_needed, inst_calc_none, 0)
				   : inst_handle_calibrate(it, inst_calt_needed, inst_calc_none, NULL, NULL, 0);
				if (rv != inst_ok) {
					printf("\nCalibration failed with error :'%s' (%s)\n",
		       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
			}
	
			/* Enable (switch or user) via uicallback trigger if possible */
			if (cap2 & inst2_user_switch_trig) {
				omode = inst_opt_trig_user_switch;
				rv = it->get_set_opt(it, omode);
				uswitch = 1;
	
			/* Or go for user via uicallback trigger */
			} else if (cap2 & inst2_user_trig) {
				omode = inst_opt_trig_user;
				rv = it->get_set_opt(it, omode);
	
			/* Or something is wrong with instrument capabilities */
			} else {
				printf("\nNo reasonable trigger mode available for this instrument\n");
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}
			if (rv != inst_ok) {
				printf("\nSetting trigger mode failed with error :'%s' (%s)\n",
		       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
				it->del(it);
				if (pfname != NULL)
					free(pfname);
				return -1;
			}

			/* Setup the keyboard trigger to return our commands */
			inst_set_uih('f', 'f', DUIH_CMND);
			inst_set_uih('F', 'F', DUIH_CMND);
			inst_set_uih('b', 'b', DUIH_CMND);
			inst_set_uih('B', 'B', DUIH_CMND);
			inst_set_uih('n', 'n', DUIH_CMND);
			inst_set_uih('N', 'N', DUIH_CMND);
			inst_set_uih('g', 'g', DUIH_CMND);
			inst_set_uih('G', 'G', DUIH_CMND);
			inst_set_uih('d', 'd', DUIH_CMND);
			inst_set_uih('D', 'D', DUIH_CMND);
			inst_set_uih('k', 'k',   DUIH_CMND);
			if (cq_json)	/* CHROMIQ_EXT: K too (Caps Lock, Shift) */
				inst_set_uih('K', 'K', DUIH_CMND);
			inst_set_uih('q', 'q', DUIH_ABORT);
			inst_set_uih('Q', 'Q', DUIH_ABORT);
			/* CHROMIQ_EXT: in JSON mode {"cmd":"quit"} arrives as Esc; the
			 * console path never sees Esc here (it's read at the menu), so
			 * register it as an abort only for the engine — stock behaviour
			 * stays byte-identical. */
			if (cq_json)
				inst_set_uih(0x1b, 0x1b, DUIH_ABORT);
			inst_set_uih(0xd, 0xd, DUIH_TRIG);	/* Return */
			inst_set_uih(' ', ' ', DUIH_TRIG);
			/* CHROMIQ_EXT: 'h', hold here ({"cmd":"hold"}), patch by patch
			 * as in strip mode (agent 33, 2026-10-23). Only ever produced by
			 * cq_uicallback from that command. */
			if (cq_json)
				inst_set_uih('h', 'h', DUIH_CMND);
			cq_gestures_for_session(it, uswitch, "patch");	/* CHROMIQ_EXT */
		}

		/* Skip to next unread if first has been read */
		/* !!! would be nice to skip padding patches !!! */
		incflag = 0;
		if (npat > 0 && scols[0]->rr != 0)
			incflag = 3;

		/* Until we're  done */
		for (;pix < npat;) {
			char buf[200], *bp = NULL, *ep = NULL;
			char ch = 0;

			/* Adjust the location */
			if (incflag > 0 && incflag <= 2) {	/* Incremente by 1 or 10 */

				if (incflag == 2)
					pix += 10;
				else
					pix++;
				pix = pix % npat;

			} else if (incflag < 0 && incflag >= -2) {	/* Decrement by 1 or 10 */

				if (incflag == -2)
					pix -= 10;
				else
					pix--;
				pix = pix % npat;
				if (pix < 0)
					pix += npat;

			} else if (incflag == 3) {		/* Increment to next unread */
				int opix = pix;

				if (pix >= npat)
					pix = 0;
				/* CHROMIQ_EXT (#156): search from AFTER the current patch.
				 *
				 * The scan used to start on `pix` itself, and in patch-by-patch
				 * mode you are always sitting on a patch you have not read yet —
				 * so the very first test matched where you already were and 'n'
				 * did nothing. Knut: "When I try command 'n' in patch-by-patch
				 * mode, the selected patch (Here standing on B3 I think) does
				 * not jump to next patch."
				 *
				 * The prompt promises "'n' for next unread", and "next" has to
				 * mean somewhere else. Starting one along still finds the same
				 * patch when it is the only unread one left, because the loop
				 * wraps and stops on `opix`.
				 *
				 * The other user of incflag 3 — the session-start skip when
				 * patch 0 has already been read — is unaffected: that patch is
				 * read, so it was being skipped either way.
				 */
				pix++;
				if (pix >= npat)
					pix = 0;
				for (;;) {
					if (scols[pix]->rr == 0 && strcmp(scols[pix]->id, "0") != 0)
						break;
					pix++;
					if (pix >= npat)
						pix = 0;
					if (pix == opix)
						break;
				}
			} else if (incflag == 4) {		/* Goto specific patch */
				int opix = pix;
				int have_target = 1;

				if (cq_json) {
					/* JSON mode: the target loc arrived via
					 * {"cmd":"goto","patch":"…"} — the uicallback stashed it
					 * in cq_goto_target. The console is off-limits here. */
					strncpy(buf, cq_goto_target, sizeof(buf) - 1);
					buf[sizeof(buf) - 1] = '\0';
					bp = buf;
				} else {
					printf("\nEnter patch to go to: %s",fl_end); do_fflush();
					/* Read in the next line from stdin. */
					if (con_fgets(buf, 200) == NULL) {
						printf("Error - unrecognised input\n");
						have_target = 0;
					} else {
						bp = buf;
					}
				}

				if (have_target && !cq_json) {
					/* Skip whitespace */
					for (; *bp != '\000' && isspace(*bp); bp++)
						;

					/* Skip non-whitespace */
					for (ep = bp; *ep != '\000' && !isspace(*ep); ep++)
						;
					*ep = '\000';
				}
				/* CHROMIQ_EXT (4.3.94, crismi2 #129): in JSON mode the target is the
				 * WHOLE "patch" string of {"cmd":"goto"}, as it arrived: the JSON
				 * string is its quoting. A chart whose Strip or Patch pattern puts a
				 * space in a name ("0 22") was cut to its first word ("0") here, the
				 * goto failed with patch_not_found and the i1iO table row stopped.
				 * The console path above is upstream's and unchanged. Only this
				 * label changes; it is compared with the chart's own locations and
				 * nothing of it is sent to the instrument. */

				if (have_target) {

					if (pix >= npat)
						pix = 0;
					for (;;) {
						if (stricmp(scols[pix]->loc, bp) == 0)
							break;
						pix++;
						if (pix >= npat)
							pix = 0;
						if (pix == opix) {
							printf("Patch '%s' not found\n",bp);
							if (cq_json)
								cq_emit_error("patch_not_found", bp);
							break;
						}
					}
				}
			}
			incflag = 0;

			/* See if there are any unread patches */
			for (i = 0; i < npat; i++) {
				if (scols[i]->rr == 0 && strcmp(scols[i]->id, "0") != 0)
					break;					/* At least one patch read */
			}

			/* CHROMIQ_EXT: tell the GUI which patch we're on (both the
			 * manual-entry and instrument branches read scols[pix] next). */
			cq_emit_spot_ready(scols[pix], scols[pix]->rr, i >= npat);

			if (xtern != 0) {	/* User entered values */
				printf("\nReady to read patch '%s' at '%s'%s\n",scols[pix]->id, scols[pix]->loc,
				       i >= npat ? "(All patches read!)" :
				       strcmp(scols[pix]->id, "0") == 0 ? " (Padding Patch)" :
				       scols[pix]->rr ? " (Already read)" : "");
				printf("Enter %s value (separated by spaces), or\n",
				       xtern == 1 ? "L*a*b*" : "XYZ");
				printf("  'f' to move forward, 'F' move forward 10,\n");
				printf("  'b' to move back, 'B; to move back 10,\n");
				printf("  'n' for next unread, 'g' to goto patch,\n");
				printf("  'd' when done, 'q' to abort, then press <return>: %s",fl_end);
				do_fflush();
	
				/* Read in the next line from stdin.
				 *
				 * CHROMIQ_EXT #159: in JSON mode stdin belongs to the command
				 * reader thread, so con_fgets here can NEVER succeed -- it
				 * returned immediately and this loop spun, emitting spot_ready
				 * without bound. That made -x and --json mutually exclusive,
				 * and a non-Argyll instrument backend impossible. The line now
				 * comes from the command channel and the parser below is
				 * reached unchanged. */
				if (cq_json) {
					if (!cq_wait_line(buf, 200)) {
						printf("Error - unrecognised input\n");
						continue;
					}
					/* A 'g' line means a goto whose LABEL arrived on its own
					 * channel. The instrument path stashes it in the
					 * uicallback; -x never runs one, so it is stashed here --
					 * without this the `incflag == 4` branch below reads an
					 * empty target and the jump silently does nothing. */
					if (buf[0] == 'g' || buf[0] == 'G') {
						strncpy(cq_goto_target, cq_take_goto(),
						        sizeof(cq_goto_target) - 1);
						cq_goto_target[sizeof(cq_goto_target) - 1] = '\0';
					}
				} else if (con_fgets(buf, 200) == NULL) {
					printf("Error - unrecognised input\n");
					continue;
				}
				/* Skip whitespace */
				for (bp = buf; *bp != '\000' && isspace(*bp); bp++)
					;

				ch = *bp;
				if (ch == '\000') {
					printf("Error - unrecognised input\n");
					continue;
				}

			} else {	/* Using instrument */

				empty_con_chars();

				printf("\nReady to read patch '%s' at '%s'%s\n",scols[pix]->id, scols[pix]->loc,
				       i >= npat ? " (All patches read!)" :
				       strcmp(scols[pix]->id, "0") == 0 ? " (Padding Patch)" :
				       scols[pix]->rr ? " (Already read)" : "");

				printf("hit 'f' to move forward, 'F' move forward 10,\n");
				printf("    'b' to move back,    'B; to move back 10,\n");
				printf("    'n' for next unread, 'g' to goto patch,\n");
				printf("    'd' when done,       'k' to calibrate, <esc> to abort,\n");

				if (uswitch)
					printf("    Instrument switch,   <return> or <space> to read:%s",fl_end);
				else
					printf("    <return> or <space> to read:%s",fl_end);
				do_fflush();

				/* CHROMIQ_EXT: a headless replay run echoes this patch's
				 * expected value back as the measurement. Inert with a
				 * real instrument. */
				if (cq_replay_active())
					cq_replay_arm_spot(scols[pix]->eXYZ);
#ifdef CQ_REPLAY_DUAL_SPOTS
				if (cq_replay_active())
					cq_replay_arm_spot_at(scols[pix]->loc);
#endif

				/* CHROMIQ_EXT: one press, exactly as the spot session reads it
				 * (cq_spot_read_once: the calibration gate, the lights, the
				 * conditions, the i1Pro 2 dual spot). */
				rv = cq_spot_read_once(it, &val);

				/* CHROMIQ_EXT: button gestures, patch by patch. A press
				 * reads the patch at once, so a double press would read it
				 * and then the next one. With gestures on, a reading the
				 * button made is held until the wait has passed with no
				 * further press: then it is kept, exactly as before. If
				 * presses followed it within the wait, it was a double or
				 * triple press: the reading is DROPPED (never stored,
				 * never written), the patch stays as it was, and the GUI
				 * is told instead. A reading made with Return or the Read
				 * button is never held. */
				if (rv == inst_ok && cq_press_trigger_age_ms() >= 0.0) {
					int gk, gaps[16];
					gk = cq_press_wait_group(gaps, 16);
					cq_press_listen(0);
					if (cq_gesture_counts_for(gk)) {
						char glab[16] = "";
						int hk = cq_gesture_hold("patch", scols[pix]->loc, gk,
						                         gaps, glab, sizeof(glab));
						if (hk == 'f')
							incflag = 1;
						else if (hk == 'b')
							incflag = -1;
						else if (hk == 'n')
							incflag = 3;
						else if (hk == CQ_KEY_GOTO) {
							strncpy(cq_goto_target, glab, sizeof(cq_goto_target) - 1);
							cq_goto_target[sizeof(cq_goto_target) - 1] = '\0';
							incflag = 4;
						}
						continue;	/* resume (this patch again), a move, or a command */
					}
				} else
					cq_press_listen(0);

				/* Deal with reading */
				if (rv == inst_ok) {
					/* Read OK */
					if (cap2 & inst2_no_feedback)
						good_beep();
					ch = '0';

				/* Deal with user trigger via user interface callback function */
				} else if ((rv & inst_mask) == inst_user_trig) {
					if (cap2 & inst2_no_feedback)
						good_beep();
					ch = inst_get_uih_char();

				/* Deal with a abort or command */
				} else if ((rv & inst_mask) == inst_user_abort) {
					int keyc = inst_get_uih_char();

					/* User issued a command */
					if (keyc & DUIH_CMND) {
						ch = keyc & 0xff;
						printf("\n");

					/* User aborted */
					} else if (keyc & DUIH_ABORT) {
						empty_con_chars();
						printf("\n\nSpot read stopped at user request!\n");
						printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
						cq_emit_simple("strip_interrupted");	/* CHROMIQ_EXT */
						if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
							printf("\n");
							/* CHROMIQ_EXT #159: `it` is only created inside
							 * `if (xtern == 0)`, so on the external-values path it
							 * is NULL and this crashed (SIGSEGV) on abort. */
							if (it != NULL)
								it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
						printf("\n");
						continue;
					}

				/* Deal with needs calibration */
				} else if ((rv & inst_mask) == inst_needs_cal) {
					inst_code ev;

					if (cap2 & inst2_no_feedback)
						bad_beep();
					printf("\nSpot read failed because instruments needs calibration\n");
					ev = cq_json
					   ? cq_handle_calibrate(it, inst_calt_needed, inst_calc_none, 0)
					   : inst_handle_calibrate(it, inst_calt_needed, inst_calc_none, NULL, NULL, 0);
					if (ev != inst_ok) {	/* Abort or fatal error */
						/* CHROMIQ_EXT #159: `it` is only created inside
						 * `if (xtern == 0)`, so on the external-values path it
						 * is NULL and this crashed (SIGSEGV) on abort. */
						if (it != NULL)
							it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					continue;
				/* Deal with a misread */
				} else if ((rv & inst_mask) == inst_misread) {
					if (cap2 & inst2_no_feedback)
						bad_beep();
					empty_con_chars();
					cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
					printf("\nStrip read failed due to misread (%s)\n",it->interp_error(it, rv));
					printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
					cq_emit_error("misread", it->interp_error(it, rv));	/* CHROMIQ_EXT */
					if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
						printf("\n");
						/* CHROMIQ_EXT #159: `it` is only created inside
						 * `if (xtern == 0)`, so on the external-values path it
						 * is NULL and this crashed (SIGSEGV) on abort. */
						if (it != NULL)
							it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					printf("\n");
					continue;
				/* Deal with a communications error */
				} else if ((rv & inst_mask) == inst_coms_fail) {
					if (cap2 & inst2_no_feedback)
						bad_beep();
					empty_con_chars();
					printf("\nStrip read failed due to communication problem.\n");
					printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
					cq_emit_coms_error(it, rv);	/* CHROMIQ_EXT; 4.3.36: + which step */
					if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
						printf("\n");
						/* CHROMIQ_EXT #159: `it` is only created inside
						 * `if (xtern == 0)`, so on the external-values path it
						 * is NULL and this crashed (SIGSEGV) on abort. */
						if (it != NULL)
							it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					printf("\n");
					if ((it->icom->port_type(it->icom) & icomt_serial)
					 && !(it->icom->port_attr(it->icom) & icomt_fastserial)) {
						/* Allow retrying at a lower baud rate */
						int tt = it->last_scomerr(it);
						if (tt & (ICOM_BRK | ICOM_FER | ICOM_PER | ICOM_OER)) {
							if (br == baud_57600) br = baud_38400;
							else if (br == baud_38400) br = baud_9600;
							else if (br == baud_9600) br = baud_4800;
							else if (br == baud_9600) br = baud_4800;
							else if (br == baud_2400) br = baud_1200;
							else br = baud_1200;
						}
						if ((rv = it->init_coms(it, br, fc, 15.0)) != inst_ok) {
#ifdef DEBUG
							printf("init_coms returned '%s' (%s)\n",
						       it->inst_interp_error(it, rv), it->interp_error(it, rv));
#endif /* DEBUG */
							/* CHROMIQ_EXT #159: `it` is only created inside
							 * `if (xtern == 0)`, so on the external-values path it
							 * is NULL and this crashed (SIGSEGV) on abort. */
							if (it != NULL)
								it->del(it);
							if (pfname != NULL)
								free(pfname);
							return -1;
						}
					}
					continue;


				} else {
					/* Some other error. Treat it as fatal */
					if (cap2 & inst2_no_feedback)
						bad_beep();
					cq_lights_say(0);	/* CHROMIQ_EXT: red twice (Beta) */
					printf("\nPatch read failed due unexpected error :'%s' (%s)\n",
			       	       it->inst_interp_error(it, rv), it->interp_error(it, rv));
					printf("Hit Esc or 'q' to give up, any other key to retry:%s",fl_end); do_fflush();
					cq_emit_error("misread", it->interp_error(it, rv));	/* CHROMIQ_EXT */
					if ((ch = cq_prompt_char()) == 0x1b || ch == 0x3 || ch == 'q' || ch == 'Q') {
						printf("\n");
						/* CHROMIQ_EXT #159: `it` is only created inside
						 * `if (xtern == 0)`, so on the external-values path it
						 * is NULL and this crashed (SIGSEGV) on abort. */
						if (it != NULL)
							it->del(it);
						if (pfname != NULL)
							free(pfname);
						return -1;
					}
					printf("\n");
					continue;
				}
			}
	
			if (ch == 'q' || ch == 0x1b || ch == 0x03) {	/* q or Esc or ^C */
				empty_con_chars();
				printf("\nAbort ? - Are you sure ? [y/n]:%s",fl_end); do_fflush();
				cq_emit_simple("abort_confirm");	/* CHROMIQ_EXT */
				if ((ch = cq_prompt_char()) == 'y' || ch == 'Y') {
					printf("\n");
					/* CHROMIQ_EXT #159: `it` is only created inside
					 * `if (xtern == 0)`, so on the external-values path it
					 * is NULL and this crashed (SIGSEGV) on abort. */
					if (it != NULL)
						it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				printf("\n");
				continue;
			} else if (cq_json && (ch == 'k' || ch == 'K')) {
				/* CHROMIQ_EXT: the engine's calibrate. Stock's branch below
				 * ends the program on ANY non-ok, a Cancel included, and with
				 * no .ti3 written (challenge 1e); here a cancel carries on,
				 * a failure locks reading until a calibration succeeds, and
				 * stopping writes the file first.
				 *
				 * Never under -x: no instrument is open there (`it` is NULL)
				 * and a 'k' line from the external-values channel used to
				 * reach the stock branch and dereference it. */
				if (xtern != 0 || it == NULL)
					continue;
				if (cq_requested_calibration(it) != 0) {
					it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				continue;
			} else if (ch == 'k') {
				inst_code ev;

				ev = cq_json
				   ? cq_handle_calibrate(it, inst_calt_available, inst_calc_none, 0)
				   : inst_handle_calibrate(it, inst_calt_available, inst_calc_none, NULL, NULL, 0);
				if (ev != inst_ok) {	/* Abort or fatal error */
					/* CHROMIQ_EXT #159: `it` is only created inside
					 * `if (xtern == 0)`, so on the external-values path it
					 * is NULL and this crashed (SIGSEGV) on abort. */
					if (it != NULL)
						it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				continue;
			} else if (cq_json && xtern == 0 && ch == 'h') {
				/* CHROMIQ_EXT (agent 33, 2026-10-23): hold HERE, patch by
				 * patch, without a reading: the strip loop's hold, for the
				 * same reason. The GUI asks for it while the window that
				 * finishes the measurement ("All Patches Read") is open,
				 * because read_sample stays armed on a complete chart and a
				 * press of a ColorMunki's or i1Pro's button triggers a
				 * reading there (munki_imp.c:2101-2133), which replaced an
				 * already-read patch and was saved at once (4.3.9 too).
				 * Switch gate open: a press is only reported. Resume offers
				 * this patch again, the moves move from it, and anything
				 * else (done, quit, a calibration request) is left for this
				 * menu. */
				char glab[16] = "";
				int hk;
				cq_emit_raw("{\"event\":\"held\",\"patch\":\"%s\","
				            "\"button\":%s,\"here\":true}", scols[pix]->loc,
				            cq_button_retry_ok(it, uswitch) ? "true" : "false");
				cq_switch_gate_set(1);
				hk = cq_hold_wait(glab, sizeof(glab));
				cq_switch_gate_set(0);
				if (hk == 'f')
					incflag = 1;
				else if (hk == 'b')
					incflag = -1;
				else if (hk == 'n')
					incflag = 3;
				else if (hk == CQ_KEY_GOTO) {
					strncpy(cq_goto_target, glab, sizeof(cq_goto_target) - 1);
					cq_goto_target[sizeof(cq_goto_target) - 1] = '\0';
					incflag = 4;
				}
				continue;	/* resume, a move, or a command for this menu */
			} else if (ch == 'f') {
				incflag = 1;
				continue;
			} else if (ch == 'F') {
				incflag = 2;
				continue;
			} else if (ch == 'b') {
				incflag = -1;
				continue;
			} else if (ch == 'B') {
				incflag = -2;
				continue;
			} else if (ch == 'n' || ch == 'N') {
				incflag = 3;
				continue;
			} else if (ch == 'g' || ch == 'G') {
				incflag = 4;
				continue;
			} else if (ch == 'd' || ch == 'D') {
				int i;
				for (i = 0; i < npat; i++) {
					if (scols[i]->rr == 0 && strcmp(scols[i]->id, "0") != 0)
						break;
				}
				if (i >= npat)
					break;			/* None unread, so done */

				/* Not all patches have been read */
				empty_con_chars();
				printf("\nDone ? - At least one unread patch (%s, %s), Are you sure [y/n]: %s",
				       scols[i]->id, scols[i]->loc, fl_end);
				do_fflush();
				cq_emit_raw("{\"event\":\"unread_confirm\",\"id\":\"%s\",\"loc\":\"%s\"}",
				            scols[i]->id, scols[i]->loc);	/* CHROMIQ_EXT */
				if ((ch = cq_prompt_char()) == 0x1b) {
					printf("\n");
					/* CHROMIQ_EXT #159: `it` is only created inside
					 * `if (xtern == 0)`, so on the external-values path it
					 * is NULL and this crashed (SIGSEGV) on abort. */
					if (it != NULL)
						it->del(it);
					if (pfname != NULL)
						free(pfname);
					return -1;
				}
				printf("\n");
				if (ch == 'y' || ch == 'Y')
					break;
				continue;

			/* Read the external sample */
	        } else if (xtern != 0 && (isdigit(*bp) || ch == '-' || ch == '+' || ch == '.')) {
				int i;

				/* For each input number */
				for (i = 0; *bp != '\000' && i < 3; i++) {
					char *tp, *nbp;

					/* Find the start of the number */
					while(*bp != '\000' && !isdigit(*bp)
					      && *bp != '-' && *bp != '+' && *bp != '.')
						bp++;
					if (!isdigit(*bp) && *bp != '-' && *bp != '+' && *bp != '.')
						break;

					/* Find the end of the number */
					for (tp = bp+1; isdigit(*tp) || *tp == 'e' || *tp == 'E'
					                || *tp == '-' || *tp == '+' || *tp == '.'; tp++)
						;
					if (*tp != '\000')
						nbp = tp+1;
					else
						nbp = tp;
					*tp = '\000';

					/* Read the number */
					scols[pix]->XYZ[i] = atof(bp);

					bp = nbp;
				}
				if (i < 3) {	/* Didn't find 3 numbers */
					printf("Error - unrecognised input\n");
					continue;
				}
				if (xtern == 1) {
					icmLab2XYZ(&icmD50, scols[pix]->XYZ,scols[pix]->XYZ);
					scols[pix]->XYZ[0] *= 100.0;
					scols[pix]->XYZ[1] *= 100.0;
					scols[pix]->XYZ[2] *= 100.0;
				}

				scols[pix]->rr = 1;		/* Has been read */
				/* CHROMIQ_EXT: M0/M1/M2 (Beta), review F5. A TYPED value
				 * has no reading in the other conditions. Not reachable
				 * today: this path needs xtern != 0, and cq_cond_for_session
				 * is only called when xtern == 0, so the conditions are never
				 * active here. Should that ever change, the pair is dropped
				 * for the session rather than kept with the values the patch
				 * had before it was typed over. */
				cq_cond_lose("typed");
				printf(" Got XYZ value %f %f %f\n",scols[pix]->XYZ[0], scols[pix]->XYZ[1], scols[pix]->XYZ[2]);
				cq_emit_patch_read(scols[pix]);		/* CHROMIQ_EXT */
				cq_write_ti3_atomic();			/* CHROMIQ_EXT: autosave per patch */

				/* Advance to next patch. */
				incflag = 1;
				
			/* We've read the spot sample */
			} else if (xtern == 0 && (ch == '0' || ch == ' ' || ch == '\r')) {	

				/* Save the reading */
				if (val.XYZ_v == 0)
					error("Instrument didn't return XYZ value");

				for (j = 0; j < 3; j++)
					scols[pix]->XYZ[j] = val.XYZ[j];

				/* Copy spectral */
				if (val.sp.spec_n > 0) {
					scols[pix]->sp = val.sp;
				}
				scols[pix]->rr = 1;		/* Has been read */
				cq_cond_file(scols[pix], 0);	/* CHROMIQ_EXT: M0/M1/M2 (Beta) */
				printf(" Patch read OK\n");
				cq_lights_say(1);	/* CHROMIQ_EXT: green twice (Beta) */
				cq_emit_patch_read(scols[pix]);		/* CHROMIQ_EXT */
				cq_write_ti3_atomic();			/* CHROMIQ_EXT: autosave per patch */

				/* Advance to next patch. */
				incflag = 1;

			} else {	/* Unrecognised response */
				continue;
			}


			/* Sanity check value */
			if (incflag && emit_warnings != 0) {
				double werror = 0.0, ex[3];

				werror = xyzLabDE(1.0, scols[pix]->XYZ, cq_expected(ex, scols[pix]->eXYZ));

				if ((accurate_expd != 0 && werror >= ACC_WERR_TH) || werror >= WERR_TH) {
#ifdef DEBUG
					printf("(Warning) Patch error %f (>35 not good, >75 bad)\n",werror);
#endif
					if (cap2 & inst2_no_feedback)
						bad_beep();
					empty_con_chars();
					printf("\nThe patch has %s unexpected response! (DeltaE %f)\n",werror > 80.0 ? "a very " : "an", werror);

					incflag = 0;		/* Don't auto move forward */
				}
			}
		}
	}		
	/* -------------------------------------------------- */

	/* clean up */
	if (it != NULL)
		it->del(it);
	if (pfname != NULL)
		free(pfname);
	return 0;
}

void
usage() {
	icompaths *icmps = NULL;
	inst2_capability cap2 = 0;
	fprintf(stderr,"Read Target Test Chart, Version %s\n",ARGYLL_VERSION_STR);
	fprintf(stderr,"Author: Graeme W. Gill, licensed under the AGPL Version 3\n");
	fprintf(stderr,"usage: chartread [-options] outfile\n");
	fprintf(stderr," -v              Verbose mode\n");
	fprintf(stderr," -c listno       Set communication port from the following list (default %d)\n",COMPORT);
	if ((icmps = new_icompaths(g_log)) != NULL) {
		icompath **paths;
		if ((paths = icmps->paths) != NULL) {
			int i;
			for (i = 0; ; i++) {
				if (paths[i] == NULL)
					break;
				fprintf(stderr,"    %d = '%s'\n",i+1,paths[i]->name);
			}
		} else
			fprintf(stderr,"    ** No ports found **\n");
	}
	fprintf(stderr," -t               Use transmission measurement mode\n");
	fprintf(stderr," -d               Use display measurement mode (white Y relative results)\n");
	cap2 = inst_show_disptype_options(stderr, " -y              ", icmps, 0, 0);
	fprintf(stderr," -e               Emissive for transparency on a light box\n");
	fprintf(stderr," -p               Measure patch by patch rather than strip\n");
	fprintf(stderr," -x [lx]          Take external values, either L*a*b* (-xl) or XYZ (-xx).\n");
	fprintf(stderr," -n               Don't save spectral information (default saves spectral)\n");
	fprintf(stderr," -l               Save CIE as D50 L*a*b* rather than XYZ\n");
	fprintf(stderr," -L               Save CIE as D50 L*a*b* as well as XYZ\n");
	fprintf(stderr," -r               Resume reading partly read chart\n");
	fprintf(stderr," -I file.cal      Override calibration info from .ti2 in resulting .ti3\n");
	fprintf(stderr," -F filter            Set filter configuration (if aplicable):\n");
	fprintf(stderr,"    n                  None (M0)\n");
	fprintf(stderr,"    5                  D50 (M1)\n");
	fprintf(stderr,"    6                  D65\n");
	fprintf(stderr,"    u                  U.V. Cut (M2)\n");
	fprintf(stderr,"    p                  Polarising filter (M3)\n");
	fprintf(stderr," -A N|A|X|G       XRGA conversion (default N)\n");
	fprintf(stderr," -N               Disable initial calibration of instrument if possible\n");
	fprintf(stderr," -B               Disable auto bi-directional strip recognition\n");
	fprintf(stderr," -b               Force auto bi-directional strip recognition\n");
	fprintf(stderr," -H               Use high resolution spectrum mode (if available)\n");
	if (cap2 & inst2_ccmx)
		fprintf(stderr," -X file.ccmx     Apply Colorimeter Correction Matrix\n");
	if (cap2 & inst2_ccss) {
		int i;
		fprintf(stderr," -X file.ccss     Use Colorimeter Calibration Spectral Samples for calibration\n");
		fprintf(stderr," -Q observ        Choose CIE Observer for CCSS instrument:\n");
#ifdef SALONEINSTLIB
		fprintf(stderr,"                   1931_2 (def), 1964_10, 2015_2, 2015_10\n");
#else /* !SALONEINSTLIB */
		fprintf(stderr,"                   1931_2 (def), 1964_10, 2015_2, 2015_10, S&B 1955_2, shaw, J&V 1978_2 or file.cmf\n");
#endif /* !SALONEINSTLIB */
	}
	fprintf(stderr," -T ratio         Modify strip patch consistency tolerance by ratio\n");
	fprintf(stderr," -S               Suppress wrong strip & unexpected value warnings\n");
//	fprintf(stderr," -Y U             Test i1pro2 UV measurement mode\n");
	fprintf(stderr," -W n|h|x         Override serial port flow control: n = none, h = HW, x = Xon/Xoff\n");
#ifndef SALONEINSTLIB
	fprintf(stderr," -P               Plot spectral if patch by patch\n");
#endif
	fprintf(stderr," -D [level]       Print debug diagnostics to stderr\n");
	fprintf(stderr," outfile          Base name for input[ti2]/output[ti3] file\n");
	if (icmps != NULL)
		icmps->del(icmps);
	exit(1);
}

/* CHROMIQ_EXT: CHARTS PRINTED WITH CHROMIQ'S OLD LABELS (#182 5965589190).
 *
 * Before 4.3.3-beta.7 ChromIQ's layout engine printed strip and patch labels
 * with its own rule (letters A..Z, AA.. when the pattern contains "A-Z",
 * otherwise 1, 2, 3 .. without limit) while writing the user's patterns into
 * the .ti2 verbatim. Where the two disagree, chartread either refuses the
 * chart ("Bad location field value") or, worse, sorts the patches into the
 * wrong order and files every reading on the wrong patch, with no error.
 *
 * That old rule IS Argyll's rule for its two default patterns: letters equal
 * "A-Z, A-Z" (up to 702), numbers equal "0-9,@-9,@-9;1-999" (up to 999). So
 * such a sheet is read as printed by swapping, IN MEMORY ONLY, each pattern
 * for its legacy equivalent, after proving that the chart's SAMPLE_LOCs are
 * exactly the grid the replacement produces. The chart file is never changed,
 * and a chart whose locations already fit its stated patterns (every default
 * pattern chart, every printtarg chart) never reaches the replacement. */
#define CQ_LEGACY_ALPHA   "A-Z, A-Z"
#define CQ_LEGACY_NUMERIC "0-9,@-9,@-9;1-999"
#define CQ_ORIGINATOR_ENGINE "ChromIQ layout engine"

static char *cq_legacy_pattern(const char *pat) {
	const char *p;
	if (pat != NULL) {
		for (p = pat; p[0] != '\000' && p[1] != '\000' && p[2] != '\000'; p++) {
			if (toupper((unsigned char)p[0]) == 'A' && p[1] == '-'
			 && toupper((unsigned char)p[2]) == 'Z')
				return CQ_LEGACY_ALPHA;
		}
	}
	return CQ_LEGACY_NUMERIC;
}

typedef struct { int o; int i; } cq_loc_ord;

static int cq_loc_ord_cmp(const void *a, const void *b) {
	const cq_loc_ord *x = (const cq_loc_ord *)a, *y = (const cq_loc_ord *)b;
	if (x->o != y->o)
		return x->o < y->o ? -1 : 1;
	return x->i < y->i ? -1 : (x->i > y->i);
}

/* 1 when every SAMPLE_LOC is the label patch_location() gives some strip
 * (< nstrips) and patch (< stipa) under these patterns, and no two name the
 * same patch. Otherwise 0, with a short reason naming the first bad location. */
static int cq_locs_fit_grid(cgats *icg, int li, alphix *paix, alphix *saix,
                            int ixord, int nstrips, int stipa,
                            char *why, size_t whylen) {
	int i, n = icg->t[0].nsets;
	cq_loc_ord *ords;

	if (paix == NULL || saix == NULL || saix->cmct <= 0) {
		snprintf(why, whylen, "the strip or patch pattern does not parse");
		return 0;
	}
	if ((ords = (cq_loc_ord *)malloc(sizeof(cq_loc_ord) * (n > 0 ? n : 1))) == NULL)
		error("Malloc failed!");
	for (i = 0; i < n; i++) {
		char *loc = (char *)icg->t[0].fdata[i][li];
		char *back;
		int o, six, pix, same;

		if ((o = patch_location_order(paix, saix, ixord, loc)) < 0) {
			snprintf(why, whylen, "location '%s' (patch %d) does not parse", loc, i + 1);
			free(ords);
			return 0;
		}
		six = o / saix->cmct;
		pix = o % saix->cmct;
		if (six >= nstrips || pix >= stipa) {
			snprintf(why, whylen, "location '%s' (patch %d) is outside the chart's "
			         "%d strips of %d patches", loc, i + 1, nstrips, stipa);
			free(ords);
			return 0;
		}
		back = patch_location(paix, saix, ixord, six, pix);
		same = back != NULL && strcmp(back, loc) == 0;
		if (back != NULL)
			free(back);
		if (!same) {
			snprintf(why, whylen, "location '%s' (patch %d) is not the label of "
			         "the patch it is read as", loc, i + 1);
			free(ords);
			return 0;
		}
		ords[i].o = o;
		ords[i].i = i;
	}
	qsort(ords, n, sizeof(cq_loc_ord), cq_loc_ord_cmp);
	for (i = 1; i < n; i++) {
		if (ords[i].o == ords[i-1].o) {
			snprintf(why, whylen, "locations '%s' and '%s' name the same patch",
			         (char *)icg->t[0].fdata[ords[i-1].i][li],
			         (char *)icg->t[0].fdata[ords[i].i][li]);
			free(ords);
			return 0;
		}
	}
	free(ords);
	return 1;
}

/* CHROMIQ_EXT: when both halves of the old labels are the same kind (both
 * letters, or both numbers), Argyll's parser cannot split a location at all
 * ("AAA" is strip A patch AA, or strip AA patch A), however the patterns are
 * written. The chart's own grid can: the old labels of every strip
 * (< nstrips) and patch (< stipa) are made with the legacy patterns, and each
 * SAMPLE_LOC must be exactly ONE of them. Then *loci receives a sort key per
 * row (strip * 256 + patch, the key chartread's chcol.loci documents, which its
 * "extra on end" rows also assume). Otherwise 0, with a reason naming the
 * first location that is missing or could be either of two patches. */
typedef struct { char *lab; int six, pix; } cq_grid_cell;

static int cq_grid_cell_cmp(const void *a, const void *b) {
	const cq_grid_cell *x = (const cq_grid_cell *)a, *y = (const cq_grid_cell *)b;
	return strcmp(x->lab, y->lab);
}

static int cq_locs_fit_legacy_grid(cgats *icg, int li, alphix *paix, alphix *saix,
                                   int ixord, int nstrips, int stipa, int *loci,
                                   char *why, size_t whylen) {
	int n = icg->t[0].nsets, ncell = nstrips * stipa;
	int i, ok = 1;
	cq_grid_cell *cells;
	char *used;

	if (paix == NULL || saix == NULL || nstrips <= 0 || stipa <= 0 || stipa >= 256) {
		snprintf(why, whylen, "the chart's strips and patches cannot be counted");
		return 0;
	}
	if ((cells = (cq_grid_cell *)calloc(ncell, sizeof(cq_grid_cell))) == NULL
	 || (used = (char *)calloc(ncell, 1)) == NULL)
		error("Malloc failed!");
	for (i = 0; i < ncell && ok; i++) {
		cells[i].six = i / stipa;
		cells[i].pix = i % stipa;
		if ((cells[i].lab = patch_location(paix, saix, ixord,
		                                   cells[i].six, cells[i].pix)) == NULL) {
			snprintf(why, whylen, "strip %d patch %d has no label of its own",
			         cells[i].six + 1, cells[i].pix + 1);
			ok = 0;
		}
	}
	if (ok)
		qsort(cells, ncell, sizeof(cq_grid_cell), cq_grid_cell_cmp);
	for (i = 0; i < n && ok; i++) {
		char *loc = (char *)icg->t[0].fdata[i][li];
		int lo = 0, hi = ncell - 1, k = -1;

		while (lo <= hi) {
			int mid = (lo + hi) / 2, c = strcmp(loc, cells[mid].lab);
			if (c == 0) { k = mid; break; }
			if (c < 0) hi = mid - 1; else lo = mid + 1;
		}
		if (k < 0) {
			snprintf(why, whylen, "location '%s' (patch %d) is not on the "
			         "chart's %d strips of %d patches", loc, i + 1, nstrips, stipa);
			ok = 0;
			break;
		}
		if ((k > 0 && strcmp(cells[k-1].lab, loc) == 0)
		 || (k + 1 < ncell && strcmp(cells[k+1].lab, loc) == 0)) {
			int k2 = (k > 0 && strcmp(cells[k-1].lab, loc) == 0) ? k - 1 : k + 1;
			snprintf(why, whylen, "location '%s' (patch %d) could be strip %d "
			         "patch %d or strip %d patch %d", loc, i + 1,
			         cells[k].six + 1, cells[k].pix + 1,
			         cells[k2].six + 1, cells[k2].pix + 1);
			ok = 0;
			break;
		}
		{
			int cell = cells[k].six * stipa + cells[k].pix;
			if (used[cell]) {
				snprintf(why, whylen, "location '%s' (patch %d) names a patch "
				         "another location already names", loc, i + 1);
				ok = 0;
				break;
			}
			used[cell] = 1;
			loci[i] = cells[k].six * 256 + cells[k].pix;
		}
	}
	for (i = 0; i < ncell; i++)
		if (cells[i].lab != NULL)
			free(cells[i].lab);
	free(cells);
	free(used);
	return ok;
}

/* CHROMIQ_EXT: Preferences ▸ Measurement's "Try it" (button gestures,
 * 2026-10-25). Opens the instrument at -c <port> exactly as a measurement
 * does, takes nothing from it but its button, and reports every group of
 * presses as {"event":"press_group","presses":n,"gaps_ms":[..]}, until
 * {"cmd":"quit"} or stdin closes. Then the instrument is closed (it->del)
 * and {"event":"button_test_end"} says so. Reads nothing, writes nothing. */
/* CHROMIQ_EXT (study, 2026-11-16): --i1io-table-scan <dir>, NULL = not asked. */
static const char *cq_tscan_dir = NULL;
/* CHROMIQ_EXT (2026-11-18): --i1io-table-dual, the dual row on the table. */
int cq_tscan_dual = 0;
/* CHROMIQ_EXT (round B, 2026-11-17): --i1io-press-wait, the i1iO table drive's
 * "Aimed" by the instrument's button (chromiq_presswait.c). */
static int cq_presswait = 0;

static int cq_run_button_test(int comport, flow_control fc) {
	icompaths *icmps = NULL;
	icompath *ipath = NULL;
	inst *it = NULL;
	inst_code rv;
	int ok;

	if (!cq_json || cq_gesture_ms <= 0) {
		fprintf(stderr, "--button-test needs --json and --gestures\n");
		return 1;
	}
	/* Tests only: prove the command line was parsed (the port it names)
	 * without opening anything, not even the list of ports. */
	if (getenv("CHROMIQ_BUTTON_TEST_PARSE_ONLY") != NULL) {
		cq_emit_raw("{\"event\":\"button_test_args\",\"port\":%d,"
		            "\"wait_ms\":%d}", comport, cq_gesture_ms);
		return 0;
	}
	if (cq_replay_active()) {
		inst_reset_uih();
		it = cq_new_replay_inst(g_log, cq_uicallback, inst_get_uicontext());
	} else {
		if ((icmps = new_icompaths(g_log)) != NULL)
			ipath = icmps->get_path(icmps, comport);
		if (ipath != NULL) {
			inst_reset_uih();
			it = new_inst(ipath, 0, g_log, cq_uicallback, inst_get_uicontext());
		}
	}
	if (it == NULL) {
		cq_emit_error("no_instrument", "");
		if (icmps != NULL)
			icmps->del(icmps);
		return 1;
	}
	cq_guard_inst(it);
	it->set_event_callback(it, cq_event_callback, (void *)it);
	if ((rv = it->init_coms(it, baud_38400, fc, 15.0)) != inst_ok
	 || (rv = it->init_inst(it)) != inst_ok) {
		cq_emit_error("no_instrument", it->interp_error(it, rv));
		it->del(it);
		if (icmps != NULL)
			icmps->del(icmps);
		return 1;
	}
	cq_exit_guard_signals();
	ok = cq_button_retry_ok(it, 1);
	cq_emit_raw("{\"event\":\"instrument\",\"model\":\"%s\",\"button\":%s,"
	            "\"wait_ms\":%d}", inst_name(it->get_itype(it)),
	            ok ? "true" : "false", cq_gesture_ms);
	cq_gesture_activate(ok);
	cq_switch_gate_set(1);
	for (;;) {
		int k = cq_poll_char();
		if (k == 0x1b || k == 'q' || k == 'Q' || k == 0x03 || cq_stdin_eof)
			break;
		cq_press_group_poll("test");
		cq_sleep_poll();
	}
	cq_switch_gate_set(0);
	cq_gesture_activate(0);
	/* Said before the close: a close that blocks is ended by the exit
	 * guard (it->del arms it), and the app has already heard the end. */
	cq_emit_simple("button_test_end");
	it->del(it);
	if (icmps != NULL)
		icmps->del(icmps);
	return 0;
}

#include "chromiq_spotsession.c"	/* CHROMIQ_EXT (item 43): --spot-session */

#ifdef CQ_FAKE_USB_TEST
#define main cq_helper_main	/* tests only: tests/spot_session_wire_test.c's main runs this */
#endif
int main(int argc, char *argv[]) {
	int i, j;
	int fa, nfa, mfa;				/* current argument we're looking at */
	int verb = 0;
	int debug = 0;
	int comport = COMPORT;			/* COM port used */
	icompaths *icmps = NULL;
	icompath *ipath = NULL;
	flow_control fc = fc_nc;		/* Default flow control */
	instType itype = instUnknown;	/* Instrument chart is targeted to */
	instType atype = instUnknown;	/* Instrument used to read the chart */
	int trans = 0;					/* Use transmission mode */
	int emis = 0;					/* Use emissive mode */
	int displ = 0;					/* 1 = Use display emissive mode, 2 = display bright rel. */
	                                /* 3 = display white rel. */
	int ditype = 0;					/* Display type selection charater(s) */
	inst_opt_filter fe = inst_opt_filter_unknown;
	int pbypatch = 0;				/* Read patch by patch */
	int disbidi = 0;				/* 1 = Disable bi-directional strip recognition, 2 = force enable */
	int highres = 0;				/* Use high res mode if available */
	double scan_tol = 1.0;			/* Patch consistency tolerance modification */
	int xtern = 0;					/* Take external values, 1 = Lab, 2 = XYZ */
	int spectral = 1;				/* Save spectral information */
	int uvmode = 0;					/* ~~~ i1pro2 test mode ~~~ */
	xcalstd scalstd = xcalstd_none;	/* X-Rite calibration standard to set */
	xcalstd ucalstd = xcalstd_none;	/* X-Rite calibration standard actually used */
	int accurate_expd = 0;			/* Expected value assumed to be accurate */
	int emit_warnings = 1;			/* Emit warnings for wrong strip, unexpected value */
	int dolab = 0;					/* 1 = Save CIE as Lab, 2 = Save CIE as XYZ and Lab */
	int doresume = 0;				/* Resume reading a chart */
	int nocal = 0;					/* Disable initial calibration */
	int doplot = 0;					/* Plot spectral of patch by patch */
	static char ccxxname[MAXNAMEL+1] = "\000";  /* Colorimeter Correction/Colorimeter Calibration name */
	icxObserverType obType = icxOT_default;		/* ccss observer */
	xspect custObserver[3];			/* If obType = icxOT_custom */
	static char inname[MAXNAMEL+10+1] = { 0 };	/* Input cgats file base name */
	static char outname[MAXNAMEL+10+1] = { 0 };	/* Output cgats file base name */
	cgats *icg;					/* input cgats structure */
	cgats *ocg;					/* output cgats structure */
	static char calname[MAXNAMEL+1] = { 0 };	/* User supplied calibration filename */
	xcal *cal = NULL;			/* Any calibration to be output as well */
	int nmask = 0;				/* Device colorant mask */
	char *pixpat = "A-Z, A-Z";			/* Pass index pattern */		
	char *sixpat = "0-9,@-9,@-9;1-999";	/* Step index pattern */		
	alphix *paix, *saix;		/* Pass and Step index generators */
	int *cq_legacy_loci = NULL;	/* CHROMIQ_EXT: sort keys from the old labels' grid */
	int ixord = 0;				/* Index order, 0 = pass then step */
	int rstart = 0;				/* Random start/chart id */
	int rand = 0;				/* Random patch order, - can use auto strip ID and Bi-Di */
	int hex = 0;				/* Hexagon pattern layout */
	time_t clk = time(0);
	struct tm *tsp = localtime(&clk);
	char *atm = asctime(tsp); /* Ascii time */
	chcol *cols;				/* Internal storage of all the patch colors */
	chcol **scols;				/* Location sorted pointers to cols */
	int nchan = 0;				/* Number of device chanels */
	int npat;					/* Number of overall patches */
	int *pis;					/* Passes in eachstrip, zero terminated */
	int stipa;					/* Steps in each Pass */
	int totpa;					/* Total Passes Needed */
	int runpat;					/* Rounded Up to (totpa * stipa) Number of patches */
	int wpat;					/* Set to index of white patch for display */
	int si;						/* Sample id index */
	int li;						/* Location id index */
	int ti;						/* Temp index */
	int fi;						/* Colorspace index */
	double plen = 7.366, glen = 2.032, tlen = 18.8;	/* Patch, gap and trailer length in mm */


	set_exe_path(argv[0]);		/* Set global exe_path and error_program */
	check_if_not_interactive();

	/* CHROMIQ_EXT: consume the long options before the stock single-char
	 * parser sees them. Without any of these the fork IS stock chartread. */
	{
		int ai, aj;
		for (ai = 1; ai < argc; ) {
			int eat = 0;
			if (strcmp(argv[ai], "--json") == 0) {
				cq_json = 1;
				cq_autosave = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--autosave") == 0) {
				cq_autosave = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--safenet") == 0) {
				cq_safenet = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--xychart") == 0) {
				cq_xychart = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--i1pro2-lights") == 0) {
				/* CHROMIQ_EXT: Preferences > Beta, the i1Pro 2 lights. */
				cq_i1pro2_lights = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--lights-signals") == 0) {
				/* CHROMIQ_EXT: inside that option, the i1Pro 2's result
				 * signals (green / red) and pulsing ready light. */
				cq_lights_signals = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--lights-red-at-once") == 0) {
				/* CHROMIQ_EXT 4.3.130, opt-in: inside that option, red at once
				 * after a refused first pass of an i1Pro 2 dual scan. */
				cq_lights_red_opt = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--lights-during-reading") == 0) {
				/* CHROMIQ_EXT: inside that option, the i1Pro 2's lights are
				 * left on during a hand-held reading, as i1Profiler does. */
				cq_lights_left_on = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--lights-quiet-ms") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT 4.3.52: inside that option, the i1Pro 2's quiet
				 * time before a reading, in ms (Preferences > Beta). Only a
				 * whole number 0..10000 is taken; anything else is ignored
				 * and the driver keeps its 2100 ms. */
				char *end = NULL;
				long v = strtol(argv[ai + 1], &end, 10);
				if (end != NULL && end != argv[ai + 1] && *end == '\0'
				 && v >= 0 && v <= 10000)
					cq_lights_quiet_ms = (int)v;
				eat = 2;
			} else if (strcmp(argv[ai], "--lights-blue-after-ms") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT 4.3.53: the waits as values (see cq_wait_arg) */
				cq_lights_blue_after_ms = cq_wait_arg(argv[ai], argv[ai + 1], 5000);
				eat = 2;
			} else if (strcmp(argv[ai], "--lights-blue-quiet-ms") == 0 && ai + 1 < argc) {
				cq_lights_blue_quiet_set_ms = cq_wait_arg(argv[ai], argv[ai + 1], 10000);
				eat = 2;
			} else if (strcmp(argv[ai], "--lamp-off-ms-i1pro2") == 0 && ai + 1 < argc) {
				cq_lamp_off_i1pro2_set_ms = cq_wait_arg(argv[ai], argv[ai + 1], 5000);
				i1pro2_cq_lamp_off_ms = cq_lamp_off_i1pro2_set_ms;	/* the driver's, i1Pro 2 only */
				eat = 2;
			} else if (strcmp(argv[ai], "--lamp-off-ms") == 0 && ai + 1 < argc) {
				cq_lamp_off_set_ms = cq_wait_arg(argv[ai], argv[ai + 1], 5000);
				i1pro_cq_lamp_off_ms = cq_lamp_off_set_ms;	/* the driver's; -1 = 1500 ms */
				eat = 2;
			} else if (strcmp(argv[ai], "--condition-dir") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT: Preferences > Beta, "X-Rite i1Pro 3: keep
				 * M0, M1 and M2": the folder the condition files go to. */
				cq_cond_dir = argv[ai + 1];
				cq_cond_req = 1;
				eat = 2;
			} else if (strcmp(argv[ai], "--dual-scale") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT: the i1Pro 2 dual scan (step 1): the glow
				 * scale (workflow/dual_scan/scale.py); 0.5..2.0 or ignored. */
				double v = atof(argv[ai + 1]);
				if (v >= 0.5 && v <= 2.0) {
					cq_dual_scale = v;
					cq_dual_req = 1;
				}
				eat = 2;
			} else if (strcmp(argv[ai], "--dual-scale-source") == 0 && ai + 1 < argc) {
				if (cq_dual_word_ok(argv[ai + 1]))
					cq_dual_source = argv[ai + 1];
				eat = 2;
			} else if (strcmp(argv[ai], "--dual-white") == 0 && ai + 1 < argc) {
				if (cq_dual_word_ok(argv[ai + 1]))
					cq_dual_white = argv[ai + 1];
				eat = 2;
			} else if (strcmp(argv[ai], "--dual-chosen") == 0 && ai + 1 < argc) {
				/* the Measure tab's M0 / M1 / M2 for a dual scan: recorded
				 * in the files (CHROMIQ_DUAL_CHOSEN), never sent as -F */
				if (strcmp(argv[ai + 1], "M0") == 0 || strcmp(argv[ai + 1], "M1") == 0
				 || strcmp(argv[ai + 1], "M2") == 0)
					cq_dual_chosen = argv[ai + 1];
				eat = 2;
			} else if (strcmp(argv[ai], "--ruler") == 0) {
				/* CHROMIQ_EXT: Preferences > Beta, the ruler check. */
				cq_ruler = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--expected-d65") == 0) {
				/* CHROMIQ_EXT (4.3.129): the chart's expected colours are
				 * targen's D65 estimate (cq_expected). */
				cq_expected_d65 = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--wrong-strip") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT (4.3.129): the wrong strip question's own
				 * switch. */
				cq_wrong_strip = strcmp(argv[ai + 1], "off") != 0;
				eat = 2;
			} else if (strcmp(argv[ai], "--margin-tolerance") == 0) {
				/* CHROMIQ_EXT: Preferences > Beta, the margin tolerance
				 * (2026-11-16): only with --ruler, only an i1Pro 2. */
				cq_margin = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--caps") == 0) {
				/* CHROMIQ_EXT: what this build can do, so the GUI can ask
				 * before it relies on it. One JSON line, then exit 0.
				 * "legacy_labels": reads sheets ChromIQ's layout engine
				 * printed with its pre-4.3.3-beta.7 labels as printed. */
				printf("{\"caps\":[\"legacy_labels\",\"file_as\",\"file_as_keeps_earlier\",\"turn\",\"gestures\",\"button_test\",\"i1pro2_lights\",\"i1pro3_lights\",\"lights_signals\",\"lights_during_reading\",\"ruler_check\",\"i1pro3_conditions\",\"margin_tolerance\",\"i1pro2_dual_conditions\",\"i1pro2_dual_scan\",\"i1io_table_dual\",\"conditions_kept\",\"lights_quiet\",\"i1pro2_dual_blue\",\"instrument_waits\",\"i1pro2_dual_fresh_start\",\"lamp_off_i1pro2\",\"spot_session\",\"wrong_strip_switch\",\"expected_d65\",\"i1pro2_red_short\",\"i1pro2_dual_keep_m0\"],\"build\":\"%s\"}\n",
				       cq_helper_build_string());
				fflush(stdout);
				return 0;
			} else if (strcmp(argv[ai], "--replay") == 0 && ai + 1 < argc) {
				cq_replay_path = argv[ai + 1];
				eat = 2;
			} else if (strcmp(argv[ai], "--gestures") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT: button gestures, "<wait ms>:<counts>",
				 * e.g. "600:23" (double and triple press have actions).
				 * The wait is clamped to 200..2000 ms. */
				const char *ga = argv[ai + 1], *gc;
				int ms = atoi(ga);
				if (ms < 200) ms = 200;
				if (ms > 2000) ms = 2000;
				cq_gesture_ms = ms;
				cq_gesture_counts = 0;
				if ((gc = strchr(ga, ':')) != NULL) {
					for (gc++; *gc >= '0' && *gc <= '9'; gc++)
						if (*gc == '2' || *gc == '3')
							cq_gesture_counts |= 1 << (*gc - '0');
				}
				eat = 2;
			} else if (strcmp(argv[ai], "--i1io-table-scan") == 0 && ai + 1 < argc) {
				/* CHROMIQ_EXT (study, 2026-11-16): the i1Pro 2's part of a row
				 * scan on an i1iO 2 table (chromiq_tablescan.c). No chart. */
				cq_tscan_dir = argv[ai + 1];
				eat = 2;
			} else if (strcmp(argv[ai], "--i1io-table-dual") == 0) {
				/* CHROMIQ_EXT (2026-11-18): the i1Pro 2 dual scan's rows on
				 * the i1iO 2 table, only with --i1io-table-scan */
				cq_tscan_dual = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--dual-table") == 0) {
				/* CHROMIQ_EXT (2026-11-18): the dual scan patch by patch on
				 * the i1iO 2 table: the dual tile is kept after a dual
				 * calibration and, under -N, taken up again for the same
				 * white (the table reads every row in a reader of its own) */
				cq_dual_table = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--i1io-press-wait") == 0) {
				/* CHROMIQ_EXT (round B, 2026-11-17): the i1iO table drive's
				 * aiming: open the i1Pro 2, report one press of its button
				 * when armed, read nothing. No chart. */
				cq_presswait = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--spot-session") == 0) {
				/* CHROMIQ_EXT (item 43, 2026-11-24): Tools > Read single
				 * patches, read by this helper: no chart, no file written,
				 * one press = one reading (chromiq_spotsession.c). */
				cq_spot_session = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--spot-conditions") == 0) {
				/* ...and keep M0, M1 and M2 of every reading where the
				 * instrument gives them (an i1Pro 3; an i1Pro 2 with the
				 * dual scan's --dual-scale). Only with --spot-session. */
				cq_spot_conditions = 1;
				eat = 1;
			} else if (strcmp(argv[ai], "--button-test") == 0) {
				/* CHROMIQ_EXT: Preferences' "Try it": open the instrument,
				 * report every group of presses, read nothing. */
				cq_button_test = 1;
				eat = 1;
			}
			if (eat > 0) {
				for (aj = ai; aj + eat <= argc; aj++)
					argv[aj] = argv[aj + eat];
				argc -= eat;
			} else
				ai++;
		}
		if (cq_json)
			cq_cmd_start();
		/* 4.3.53: the waits in use, said once, only when ChromIQ passed any
		 * (without them nothing is printed, as before) */
		if (cq_json && cq_waits_given)
			cq_emit_raw("{\"event\":\"waits\",\"lamp_off_ms\":%d,\"lamp_off_i1pro2_ms\":%d,"
			            "\"blue_quiet_ms\":%d,\"blue_after_ms\":%d,\"ignored\":\"%s\"}",
			            cq_lamp_off_set_ms, cq_lamp_off_i1pro2_set_ms, cq_lights_blue_quiet_set_ms,
			            cq_lights_blue_after_now(), cq_waits_ignored);
		if (cq_replay_path != NULL && cq_replay_load(cq_replay_path))
			error("Failed to load replay script '%s'", cq_replay_path);
	}

	if (argc <= 1 && !cq_button_test && cq_tscan_dir == NULL && !cq_presswait
	 && !cq_spot_session)	/* CHROMIQ_EXT: "Try it" needs no chart */
		usage();

	/* Process the arguments */
	mfa = 1;        /* Minimum final arguments */
	/* CHROMIQ_EXT: "Try it" has no outfile, so a flag's separate value (the
	 * "1" of "-c 1") is taken only if no final argument is reserved for it
	 * (Basti's ColorMunki, 2026-10-25: usage instead of the instrument). */
	if (cq_button_test || cq_tscan_dir != NULL || cq_presswait || cq_spot_session)
		mfa = 0;
	for (fa = 1;fa < argc;fa++) {
		nfa = fa;					/* skip to nfa if next argument is used */
		if (argv[fa][0] == '-') {		/* Look for any flags */
			char *na = NULL;		/* next argument after flag, null if none */

			if (argv[fa][2] != '\000')
				na = &argv[fa][2];		/* next is directly after flag */
			else {
				if ((fa+1+mfa) < argc) {
					if (argv[fa+1][0] != '-') {
						nfa = fa + 1;
						na = argv[nfa];		/* next is seperate non-flag argument */
					}
				}
			}

			if (argv[fa][1] == '?')
				usage();

			/* Verbose */
			else if (argv[fa][1] == 'v') {
				verb = 1;
				g_log->verb = verb;

			/* No auto calibration */
			} else if (argv[fa][1] == 'N') {
				nocal = 1;
				cq_dd_nocal = 1;	/* CHROMIQ_EXT: the table's dual rows (--dual-table) */
			}

			/* Disable bi-directional strip recognition */
			else if (argv[fa][1] == 'B')
				disbidi = 1;

			/* Force enable bi-directional strip recognition */
			else if (argv[fa][1] == 'b')
				disbidi = 2;

			/* High res mode */
			else if (argv[fa][1] == 'H')
				highres = 1;

			/* Colorimeter Correction Matrix or */
			/* or Colorimeter Calibration Spectral Samples */
			else if (argv[fa][1] == 'X') {
				int ix;
				fa = nfa;
				if (na == NULL) usage();
				strncpy(ccxxname,na,MAXNAMEL-1); ccxxname[MAXNAMEL-1] = '\000';

			/* CCSS Spectral Observer type */
			} else if (argv[fa][1] == 'Q') {
				fa = nfa;
				if (na == NULL) usage();
				if (strcmp(na, "1931_2") == 0) {			/* Classic 2 degree */
					obType = icxOT_CIE_1931_2;
				} else if (strcmp(na, "1964_10") == 0) {	/* Classic 10 degree */
					obType = icxOT_CIE_1964_10;
				} else if (strcmp(na, "2015_2") == 0) {		/* Latest 2 degree */
					obType = icxOT_CIE_2015_2;
				} else if (strcmp(na, "2015_10") == 0) {	/* Latest 10 degree */
					obType = icxOT_CIE_2015_10;
#ifndef SALONEINSTLIB
				} else if (strcmp(na, "1955_2") == 0) {		/* Stiles and Burch 1955 2 degree */
					obType = icxOT_Stiles_Burch_2;
				} else if (strcmp(na, "1978_2") == 0) {		/* Judd and Voss 1978 2 degree */
					obType = icxOT_Judd_Voss_2;
				} else if (strcmp(na, "shaw") == 0) {		/* Shaw and Fairchilds 1997 2 degree */
					obType = icxOT_Shaw_Fairchild_2;
#endif /* !SALONEINSTLIB */
				} else {	/* Assume it's a filename */
					obType = icxOT_custom;
					if (read_cmf(custObserver, na) != 0)
						usage();
				}
			}

			/* Scan tolerance ratio */
			else if (argv[fa][1] == 'T') {
				fa = nfa;
				if (na == NULL)
					usage();
				scan_tol = atof(na);

			/* Suppress warnings */
			} else if (argv[fa][1] == 'S') {
				emit_warnings = 0;

			/* Serial port flow control */
			} else if (argv[fa][1] == 'W') {
				fa = nfa;
				if (na == NULL) usage();
				if (na[0] == 'n' || na[0] == 'N')
					fc = fc_None;
				else if (na[0] == 'h' || na[0] == 'H')
					fc = fc_Hardware;
				else if (na[0] == 'x' || na[0] == 'X')
					fc = fc_XonXOff;
				else
					usage();


			/* Debug coms */
			} else if (argv[fa][1] == 'D') {
				debug = 1;
				if (na != NULL && na[0] >= '0' && na[0] <= '9') {
					debug = atoi(na);
					fa = nfa;
				}
				g_log->debug = debug;

			/* COM port  */
			} else if (argv[fa][1] == 'c') {
				fa = nfa;
				if (na == NULL) usage();
				comport = atoi(na);
				if (comport < 1 || comport > 99) usage();

			/* Request transmission measurement */
			} else if (argv[fa][1] == 't') {
				emis = 0;
				trans = 1;
				displ = 0;

			/* Request display measurement */
			} else if (argv[fa][1] == 'd') {

				emis = 0;
				trans = 0;
				displ = 2;

			/* Request emissive measurement */
			} else if (argv[fa][1] == 'e') {
				emis = 1;
				trans = 0;
				displ = 0;

			/* Display type */
			} else if (argv[fa][1] == 'y') {
				fa = nfa;
				if (na == NULL) usage();
				ditype = na[0];
				if (ditype == '_' && na[1] != '\000')
					ditype = ditype << 8 | na[1];


			/* Request patch by patch measurement */
			} else if (argv[fa][1] == 'p') {
				pbypatch = 1;

			/* Request external values */
			} else if (argv[fa][1] == 'x') {
				fa = nfa;
				if (na == NULL) usage();

				if (na[0] == 'l' || na[0] == 'L')
					xtern = 1;
				else if (na[0] == 'x' || na[0] == 'X')
					xtern = 2;
				else
					usage();

			/* Turn off spectral measurement */
			} else if (argv[fa][1] == 'n')
				spectral = 0;

			/* Save as Lab */
			else if (argv[fa][1] == 'l')
				dolab = 1;

			/* Save as Lab */
			else if (argv[fa][1] == 'L')
				dolab = 2;

			/* Resume reading a chart */
			else if (argv[fa][1] == 'r') {
				doresume = 1;
				cq_resuming = 1;	/* CHROMIQ_EXT: the dual scan's resume rule */
			}

			/* Printer calibration info */
			else if (argv[fa][1] == 'I') {
				fa = nfa;
				if (na == NULL) usage();
				strncpy(calname,na,MAXNAMEL); calname[MAXNAMEL] = '\000';
			}

			/* Extra flags */
			else if (argv[fa][1] == 'Y') {
				fa = nfa;
				if (na == NULL)
					usage();	/* "Parameter expected after -Y" */

				{
					usage();	/* "-Y parameter '%c' not recognised",na[0] */
				}
			}

			/* Filter configuration */
			else if (argv[fa][1] == 'F') {
				fa = nfa;
				if (na == NULL) usage();
				if (na[0] == 'n' || na[0] == 'N')
					fe = inst_opt_filter_none;
				else if (na[0] == '5')
					fe = inst_opt_filter_D50;
				else if (na[0] == '6')
					fe = inst_opt_filter_D65;
				else if (na[0] == 'u' || na[0] == 'U')
					fe = inst_opt_filter_UVCut;
				else if (na[0] == 'p' || na[0] == 'P')
					fe = inst_opt_filter_pol;
				else
					usage();

			/* XRGA conversion */
			} else if (argv[fa][1] == 'A') {
				fa = nfa;
				if (na == NULL) usage();
				if (na[0] == 'N')
					scalstd = xcalstd_none;
				else if (na[0] == 'A')
					scalstd = xcalstd_xrga;
				else if (na[0] == 'X')
					scalstd = xcalstd_xrdi;
				else if (na[0] == 'G')
					scalstd = xcalstd_gmdi;
				else
					usage();

#ifndef SALONEINSTLIB
			/* Plot spectral patch by patch */
			} else if (argv[fa][1] == 'P') {
				doplot = 1;
#endif
			} else 
				usage();
		} else
			break;
	}

	/* CHROMIQ_EXT: Preferences' "Try it" needs no chart. */
	if (cq_button_test)
		return cq_run_button_test(comport, fc);
	/* CHROMIQ_EXT (study, 2026-11-16): the i1iO 2 table scan needs no chart. */
	if (cq_tscan_dir != NULL)
		return cq_run_table_scan(comport, fc, cq_tscan_dir, cq_guard_inst);
	/* CHROMIQ_EXT (round B): the table drive's button wait needs no chart. */
	if (cq_presswait)
		return cq_run_press_wait(comport, fc, cq_guard_inst);
	/* CHROMIQ_EXT (item 43): Read single patches needs no chart either. */
	if (cq_spot_session)
		return cq_run_spot_session(comport, fc, nocal, highres);

	/* Get the file name argument */
	if (fa >= argc || argv[fa][0] == '-') usage();
    strncpy(inname,argv[fa],MAXNAMEL); inname[MAXNAMEL] = '\000';
	strcat(inname,".ti2");
    strncpy(outname,argv[fa++],MAXNAMEL); outname[MAXNAMEL] = '\000';
	strcat(outname,".ti3");


	/* See if there is an environment variable ccxx */
	if (ccxxname[0] == '\000') {
		char *na;
		if ((na = getenv("ARGYLL_COLMTER_CAL_SPEC_SET")) != NULL) {
			strncpy(ccxxname,na,MAXNAMEL-1); ccxxname[MAXNAMEL-1] = '\000';

		} else if ((na = getenv("ARGYLL_COLMTER_COR_MATRIX")) != NULL) {
			strncpy(ccxxname,na,MAXNAMEL-1); ccxxname[MAXNAMEL-1] = '\000';
		}
	}

	icg = new_cgats();				/* Create a CGATS structure */
	icg->add_other(icg, "CTI2"); 	/* our special input type is Calibration Target Information 2 */
	icg->add_other(icg, "CAL");		/* There may be a calibration too */

	if (icg->read_name(icg, inname))
		error("CGATS file read error : %s",icg->e.m);

	if (icg->ntables == 0 || icg->t[0].tt != tt_other || icg->t[0].oi != 0)
		error ("Input file isn't a CTI2 format file");
	if (icg->ntables < 1)
		error ("Input file doesn't contain at least one table");

	if ((npat = icg->t[0].nsets) <= 0)
		error ("No sets of data in first table");

	/* Setup output cgats file */
	ocg = new_cgats();				/* Create a CGATS structure */
	ocg->add_other(ocg, "CTI3"); 		/* our special type is Calibration Target Information 3 */
	ocg->add_table(ocg, tt_other, 0);	/* Start the first table */

	ocg->add_kword(ocg, 0, "DESCRIPTOR", "Argyll Calibration Target chart information 3",NULL);
	ocg->add_kword(ocg, 0, "ORIGINATOR", "Argyll chartread", NULL);
	atm[strlen(atm)-1] = '\000';	/* Remove \n from end */
	ocg->add_kword(ocg, 0, "CREATED",atm, NULL);
	if (displ != 0)
		ocg->add_kword(ocg, 0, "DEVICE_CLASS","DISPLAY", NULL);	/* What sort of device this is */
	else
		ocg->add_kword(ocg, 0, "DEVICE_CLASS","OUTPUT", NULL);	/* What sort of device this is */

	/* CHROMIQ_EXT #159: instruments ChromIQ drives itself, which ArgyllCMS has
	 * no enum for. They are only ever read with external values (-x): chartread
	 * opens no instrument, so nothing downstream needs an instType. Recognising
	 * the name here is what stops the gate below rejecting an honest chart.
	 *
	 * The honest name is deliberate (Basti's ruling, #159 section 7). Borrowing
	 * an existing instrument's name would let the chart through, but every
	 * is_colormunki()-style consumer in ChromIQ would then lie about what took
	 * the readings.
	 *
	 * Stock ArgyllCMS chartread still refuses such a chart. That is the
	 * accepted cost of not lying, and ChromIQ warns the user about it both when
	 * the chart is created and when it is measured. */
	if (itype == instUnknown
	 && (ti = icg->find_kword(icg, 0, "TARGET_INSTRUMENT")) >= 0
	 && cq_is_external_instrument(icg->t[0].kdata[ti])) {
		if (xtern == 0) {
			/* CHROMIQ_EXT #159: say WHY on the event stream before dying.
			 *
			 * measure_manager falls back to stock chartread when the engine
			 * exits non-zero having emitted NO event -- and it then reports
			 * "unknown error", because the reason only ever went to stderr.
			 * Stock chartread cannot know this name either, so the fallback is
			 * guaranteed to fail a second time and more confusingly. Emitting
			 * here gives the GUI the real reason and lets it suppress a
			 * fallback that could never work. */
			cq_emit_raw("{\"event\":\"error\",\"kind\":\"chart_refused\","
			            "\"instrument\":\"%s\",\"detail\":\"needs external "
			            "values (-x); ChromIQ drives this instrument itself\"}",
			            icg->t[0].kdata[ti]);
			error("The chart was made for '%s', which ChromIQ reads itself. "
			      "Measure it in ChromIQ, or use -x to supply values.",
			      icg->t[0].kdata[ti]);
		}
		/* Carry the chart's own instrument name into the .ti3 (A3): without
		 * this the result claims "Unknown Instrument", and ChromIQ then offers
		 * FWA on a measurement that has no spectral data at all. */
		ocg->add_kword(ocg, 0, "TARGET_INSTRUMENT", icg->t[0].kdata[ti], NULL);
		cq_external_instrument_named = 1;
	}

	if (itype == instUnknown && !cq_external_instrument_named) {
		if ((ti = icg->find_kword(icg, 0, "TARGET_INSTRUMENT")) >= 0) {

				if ((itype = inst_enum(icg->t[0].kdata[ti])) == instUnknown)
					error ("Unrecognised chart target instrument '%s'", icg->t[0].kdata[ti]);
		} else {
			itype = instI1Pro;		/* Default chart target instrument */
		}
	}

	if ((ti = icg->find_kword(icg, 0, "SINGLE_DIM_STEPS")) >= 0)
		ocg->add_kword(ocg, 0, "SINGLE_DIM_STEPS",icg->t[0].kdata[ti], NULL);

	if ((ti = icg->find_kword(icg, 0, "COMP_GREY_STEPS")) >= 0)
		ocg->add_kword(ocg, 0, "COMP_GREY_STEPS",icg->t[0].kdata[ti], NULL);

	if ((ti = icg->find_kword(icg, 0, "MULTI_DIM_STEPS")) >= 0)
		ocg->add_kword(ocg, 0, "MULTI_DIM_STEPS",icg->t[0].kdata[ti], NULL);

	if ((ti = icg->find_kword(icg, 0, "FULL_SPREAD_PATCHES")) >= 0)
		ocg->add_kword(ocg, 0, "FULL_SPREAD_PATCHES",icg->t[0].kdata[ti], NULL);
	
	if ((ti = icg->find_kword(icg, 0, "ACCURATE_EXPECTED_VALUES")) >= 0
	 && strcmp(icg->t[0].kdata[ti], "true") == 0)
		accurate_expd = 1;

	if ((ti = icg->find_kword(icg, 0, "STEPS_IN_PASS")) < 0)
		error ("Input file doesn't contain keyword STEPS_IN_PASS");
	stipa = atoi(icg->t[0].kdata[ti]);

	/* Old style */
	if ((ti = icg->find_kword(icg, 0, "PASSES_IN_STRIPS")) >= 0) {
		char *paists = icg->t[0].kdata[ti];
		int nstr;

		/* Count the number of strips (sheets) */
		for (nstr = 0; paists[nstr] != '\000'; nstr++)
			;

		/* Allocate space for passes in strips */
		if ((pis = (int *)calloc(sizeof(int), nstr+1)) == NULL)
			error("Malloc failed!");

		/* Set the number or passes per strip */
		for (i = 0; i < nstr; i++) {
			pis[i] = b62_int(&paists[i]);
		}
		pis[i] = 0;

	/* New style */
	} else if ((ti = icg->find_kword(icg, 0, "PASSES_IN_STRIPS2")) >= 0) {
		char *cp, *paists = icg->t[0].kdata[ti];
		int nstr;


		/* Count the number of strips (sheets) */
		for (nstr = 1, cp = paists; *cp != '\000'; cp++) {
			if (*cp == ',') {
				nstr++;
				*cp = '\000';
			}
		}


		/* Allocate space for passes in strips */
		if ((pis = (int *)calloc(sizeof(int), nstr+1)) == NULL)
			error("Malloc failed!");

		/* Set the number or passes per strip */
		for (i = 0, cp = paists; i < nstr; i++) {
			pis[i] = atoi(cp);
			cp += strlen(cp) + 1;
		}
		pis[i] = 0;
		
	} else
		error ("Input file doesn't contain keyword PASSES_IN_STRIPS");

	/* Get specified location indexing patterns */
	if ((ti = icg->find_kword(icg, 0, "STRIP_INDEX_PATTERN")) >= 0)
		pixpat = icg->t[0].kdata[ti];
	if ((ti = icg->find_kword(icg, 0, "PATCH_INDEX_PATTERN")) >= 0)
		sixpat = icg->t[0].kdata[ti];
	if ((ti = icg->find_kword(icg, 0, "INDEX_ORDER")) >= 0) {
		if (strcmp(icg->t[0].kdata[ti], "PATCH_THEN_STRIP") == 0)
			ixord = 1;
	}

	if ((ti = icg->find_kword(icg, 0, "RANDOM_START")) >= 0) {
		rstart = atoi(icg->t[0].kdata[ti]);
		rand = 1;
	} else if ((ti = icg->find_kword(icg, 0, "CHART_ID")) >= 0) {
		rstart = atoi(icg->t[0].kdata[ti]);
		rand = 0;
	}

	if ((ti = icg->find_kword(icg, 0, "HEXAGON_PATCHES")) >= 0)
		hex = 1;

	paix = new_alphix(pixpat);
	saix = new_alphix(sixpat);

	/* CHROMIQ_EXT #182 5965589190: a sheet ChromIQ's layout engine printed
	 * with its old labels is read as printed (see cq_legacy_pattern above).
	 * Only when the chart's locations do NOT fit its stated patterns; every
	 * chart that fits takes exactly the stock path below. */
	if ((ti = icg->find_kword(icg, 0, "ORIGINATOR")) >= 0
	 && strcmp(icg->t[0].kdata[ti], CQ_ORIGINATOR_ENGINE) == 0
	 && (li = icg->find_field(icg, 0, "SAMPLE_LOC")) >= 0
	 && icg->t[0].ftype[li] == cs_t) {
		int nstrips = 0;
		char why[300], lwhy[300];

		for (i = 0; pis[i] != 0; i++)
			nstrips += pis[i];
		if (!cq_locs_fit_grid(icg, li, paix, saix, ixord, nstrips, stipa,
		                      why, sizeof(why))) {
			char *lpix = cq_legacy_pattern(pixpat);
			char *lsix = cq_legacy_pattern(sixpat);
			alphix *lpaix = new_alphix(lpix);
			alphix *lsaix = new_alphix(lsix);

			int fits = cq_locs_fit_grid(icg, li, lpaix, lsaix, ixord, nstrips,
			                            stipa, lwhy, sizeof(lwhy));

			/* Both halves the same kind: Argyll's parser cannot split the
			 * old labels, but the chart's own grid may (one strip and patch
			 * per location). The sort keys then come from the grid; every
			 * label the reader shows still comes from the legacy patterns. */
			if (!fits) {
				if ((cq_legacy_loci = (int *)calloc(icg->t[0].nsets > 0
				                       ? icg->t[0].nsets : 1, sizeof(int))) == NULL)
					error("Malloc failed!");
				fits = cq_locs_fit_legacy_grid(icg, li, lpaix, lsaix, ixord,
				                               nstrips, stipa, cq_legacy_loci,
				                               lwhy, sizeof(lwhy));
				if (!fits) {
					free(cq_legacy_loci);
					cq_legacy_loci = NULL;
				}
			}
			if (fits) {
				if (verb)
					printf("Chart printed with ChromIQ's earlier labels (%s): "
					       "reading it with strip pattern '%s' and patch "
					       "pattern '%s'%s\n", why, lpix, lsix,
					       cq_legacy_loci != NULL ? ", in the chart's own grid" : "");
				if (paix != NULL)
					paix->del(paix);
				if (saix != NULL)
					saix->del(saix);
				paix = lpaix;
				saix = lsaix;
				pixpat = lpix;
				sixpat = lsix;
			} else {
				char detail[700];
				snprintf(detail, sizeof(detail),
				         "the patch locations fit neither the chart's patterns "
				         "('%s', '%s') nor ChromIQ's earlier labels: %s",
				         pixpat, sixpat, lwhy);
				cq_emit_error("chart_unreadable", detail);
				error("This chart cannot be read: %s", detail);
			}
		}
	}

	if (paix == NULL)
		error("Strip indexing pattern '%s' doesn't parse",pixpat);

	if (saix == NULL)
		error("Patch in strip indexing pattern '%s' doesn't parse",sixpat);

	if ((ti = icg->find_kword(icg, 0, "TOTAL_INK_LIMIT")) >= 0)
		ocg->add_kword(ocg, 0, "TOTAL_INK_LIMIT",icg->t[0].kdata[ti], NULL);
	if ((ti = icg->find_kword(icg, 0, "FINAL_TOTAL_INK_LIMIT")) >= 0)
		ocg->add_kword(ocg, 0, "FINAL_TOTAL_INK_LIMIT",icg->t[0].kdata[ti], NULL);
	if ((ti = icg->find_kword(icg, 0, "TEXT_SPACER_TOTAL_INK_LIMIT")) >= 0)
		ocg->add_kword(ocg, 0, "TEXT_SPACER_TOTAL_INK_LIMIT",icg->t[0].kdata[ti], NULL);
	if ((ti = icg->find_kword(icg, 0, "FINAL_TEXT_SPACER_TOTAL_INK_LIMIT")) >= 0)
		ocg->add_kword(ocg, 0, "FINAL_TEXT_SPACER_TOTAL_INK_LIMIT",icg->t[0].kdata[ti], NULL);

	if (itype == instDTP20
	 || itype == instDTP41) {	/* DTP20/41 specific info */
		if ((ti = icg->find_kword(icg, 0, "PATCH_LENGTH")) < 0)
			error ("Input file doesn't contain keyword PATCH_LENGTH");
		plen = atof(icg->t[0].kdata[ti]);
		if ((ti = icg->find_kword(icg, 0, "GAP_LENGTH")) < 0)
			error ("Input file doesn't contain keyword GAP_LENGTH");
		glen = atof(icg->t[0].kdata[ti]);
		if ((ti = icg->find_kword(icg, 0, "TRAILER_LENGTH")) < 0) {
			tlen = 18.0;	/* Default for backwards compatibility */
		} else 
			tlen = atof(icg->t[0].kdata[ti]);
	}

	if (verb) {
		printf("Steps in each Pass = %d\n",stipa);
		printf("Passes in each Strip = ");
		for (i = 0; pis[i] != 0; i++) {
			printf("%s%d",i > 0 ? ", " : "", pis[i]);
		}
		printf("\n");
	}

	/* Fields we want */

	if ((si = icg->find_field(icg, 0, "SAMPLE_ID")) < 0)
		error ("Input file doesn't contain field SAMPLE_ID");
	if (icg->t[0].ftype[si] != nqcs_t)
		error ("Field SAMPLE_ID is wrong type");
	ocg->add_field(ocg, 0, "SAMPLE_ID", nqcs_t);

	if ((li = icg->find_field(icg, 0, "SAMPLE_LOC")) < 0)
		error ("Input file doesn't contain field SAMPLE_LOC");
	if (icg->t[0].ftype[li] != cs_t)
		error ("Field SAMPLE_LOC is wrong type");
	ocg->add_field(ocg, 0, "SAMPLE_LOC", cs_t);

	totpa = (npat + stipa -1)/stipa;	/* Total passes for all strips */
	runpat = stipa * totpa;				/* Rounded up totao number of patches */
	if (runpat < npat)		/* (If pattern doesn't match patches) */
		runpat = npat;
	if ((cols = (chcol *)malloc(sizeof(chcol) * runpat)) == NULL)
		error("Malloc failed!");
	if ((scols = (chcol **)calloc(sizeof(chcol *), runpat)) == NULL)
		error("Malloc failed!");

	/* Figure out the color space */
	if ((fi = icg->find_kword(icg, 0, "COLOR_REP")) < 0)
		error ("Input file doesn't contain keyword COLOR_REP");

	if ((nmask = icx_char2inkmask(icg->t[0].kdata[fi])) != 0) {
		int i, j, ii;
		int chix[ICX_MXINKS];	/* Device chanel indexes */
		int xyzix[3];			/* XYZ/Lab chanel indexes */
		char *ident;			/* Full ident */
		char *bident;			/* Base ident */
		char *xyzfname[3] = { "XYZ_X", "XYZ_Y", "XYZ_Z" };
		char *labfname[3] = { "LAB_L", "LAB_A", "LAB_B" };
		int gotexyz = 1;		/* Flag set if input file already has approx XYZ */ 
		icxColorantLu *clu;	/* Xcolorants model based Device -> CIE */

		nchan = icx_noofinks(nmask);
		ident = icx_inkmask2char(nmask, 1); 
		bident = icx_inkmask2char(nmask, 0); 

		/* Device channels */
		for (j = 0; j < nchan; j++) {
			int imask;
			char fname[100];

			imask = icx_index2ink(nmask, j);
			sprintf(fname,"%s_%s",nmask == ICX_W || nmask == ICX_K ? "GRAY" : bident,
			                      icx_ink2char(imask));

			if ((ii = icg->find_field(icg, 0, fname)) < 0)
				error ("Input file doesn't contain field %s",fname);
			if (icg->t[0].ftype[ii] != r_t)
				error ("Field %s is wrong type - expect float",fname);
	
			ocg->add_field(ocg, 0, fname, r_t);
			chix[j] = ii;
		}

		/* Approximate XYZ */
		for (j = 0; j < 3; j++) {
			if ((ii = icg->find_field(icg, 0, xyzfname[j])) >= 0) {
				if (icg->t[0].ftype[ii] != r_t)
					error ("Field %s is wrong type - expect float",xyzfname[j]);
				xyzix[j] = ii;
			} else {
				gotexyz = 0;
			}
		}

		/* Measured XYZ and/or Lab */
		if (dolab == 0 || dolab == 2) {
			for (j = 0; j < 3; j++)
				ocg->add_field(ocg, 0, xyzfname[j], r_t);
		} 
		if (dolab == 1 || dolab == 2) {
			for (j = 0; j < 3; j++)
				ocg->add_field(ocg, 0, labfname[j], r_t);
		}

		if ((clu = new_icxColorantLu(nmask)) == NULL)
			error ("Creation of xcolorant lu object failed");

		{
			char fname[100];
			if (dolab)
				sprintf(fname, "%s_LAB", ident);
			else
				sprintf(fname, "%s_XYZ", ident);
			ocg->add_kword(ocg, 0, "COLOR_REP", fname, NULL);
		}

		/* Read all the test patches in */
		for (i = 0; i < npat; i++) {
			cols[i].id = ((char *)icg->t[0].fdata[i][si]);
			cols[i].loc = ((char *)icg->t[0].fdata[i][li]);
			cols[i].n  = nchan;
			for (j = 0; j < nchan; j++)
				cols[i].dev[j] = *((double *)icg->t[0].fdata[i][chix[j]]) / 100.0;
			if (gotexyz) {
				for (j = 0; j < 3; j++)
					cols[i].eXYZ[j] = *((double *)icg->t[0].fdata[i][xyzix[j]]);
			} else {
				clu->dev_to_XYZ(clu, cols[i].eXYZ, cols[i].dev);
				for (j = 0; j < 3; j++)
					cols[i].eXYZ[j] *= 100.0;
			}
			cols[i].XYZ[0] = cols[i].XYZ[1] = cols[i].XYZ[2] = -1.0;
		}

		for (; i < runpat; i++) {
			cols[i].id = cols[i].loc = "-1";
			for (j = 0; j < nchan; j++)
				cols[i].dev[j] = 0.0;
			clu->dev_to_XYZ(clu, cols[i].eXYZ, cols[i].dev);
			for (j = 0; j < 3; j++)
				cols[i].eXYZ[j] *= 100.0;
			cols[i].XYZ[0] = cols[i].XYZ[1] = cols[i].XYZ[2] = -1.0;
		}

		clu->del(clu);
		free(ident);
		free(bident);
	} else
		error ("Input file keyword COLOR_REP has unknown value");

	/* Read any user supplied calibration information */
	if (calname[0] != '\000') {
		if ((cal = new_xcal()) == NULL)
			error("new_xcal failed");
		if ((cal->read(cal, calname)) != 0)
			error("%s",cal->e.m);
	}


	/* If the user hasn't overridden it, get any calibration in the .ti2 */
	if (cal == NULL) {			/* No user supplied calibration info */
		int oi, tab;

		oi = icg->get_oi(icg, "CAL");

		for (tab = 0; tab < icg->ntables; tab++) {
			if (icg->t[tab].tt == tt_other && icg->t[tab].oi == oi) {
				break;
			}
		}
		if (tab < icg->ntables) {
			if ((cal = new_xcal()) == NULL) {
				error("new_xcal failed");
			}
			if (cal->read_cgats(cal, icg, tab, inname) != 0)  {
				error("%s",cal->e.m);
			}
		}
	}

	/* If there is calibration information, write it to the .ti3 */
	if (cal != NULL) {
		if (cal->write_cgats(cal, ocg) != 0) {
			error("%s",cal->e.m);
		}
		cal->del(cal);
		cal = NULL;
	}


	/* Set up the location sorted array of pointers. */
	/* If the order is not randomized, we don't care what form */
	/* the location identifiers take - i.e. they can be arbitrary. */
	{
		int badloc = 0;
		int badi = -1;			/* CHROMIQ_EXT: first patch whose location fails */

		for (i = 0; i < npat; i++) {
			scols[i] = &cols[i];
			if (cq_legacy_loci != NULL)		/* CHROMIQ_EXT: proven unique above */
				cols[i].loci = cq_legacy_loci[i];
			else if ((cols[i].loci = patch_location_order(paix, saix, ixord, cols[i].loc)) < 0) {
				badloc = 1;
				if (badi < 0)
					badi = i;
			}
		}
		for (; i < runpat; i++) {	/* Extra on end */
			scols[i] = &cols[i];
			cols[i].loci = (totpa-1) * (256 - stipa) + i; 
/* printf("~~extra = %d, %d\n",cols[i].loci >> 8, cols[i].loci & 255); */
		}

		/* Reset 'read' flag and all data */
		for (i = 0; i < runpat; i++) {
			cols[i].rr = 0;
			cols[i].XYZ[0] = -1.0;
			cols[i].XYZ[1] = -1.0;
			cols[i].XYZ[2] = -1.0;
			cols[i].sp.spec_n = 0;
		}

		/* CHROMIQ_EXT: stock chartread printed cols[i] here AFTER the loop,
		 * i.e. the slot one past the last patch ("'(null)' on patch 266"),
		 * never the location that failed. Name the first bad one, and say it
		 * on the event stream: stock chartread fails on it the same way, so
		 * ChromIQ must not fall back to it. */
		if (rand && badloc) {
			char detail[300];
			snprintf(detail, sizeof(detail), "location '%s' (patch %d) does not "
			         "fit the chart's strip and patch patterns",
			         cols[badi].loc, badi + 1);
			cq_emit_error("chart_unreadable", detail);
			error ("Bad location field value '%s' on patch %d", cols[badi].loc, badi + 1);
		}

		if (!badloc) {
#define HEAP_COMPARE(A,B) (A->loci < B->loci)
			HEAPSORT(chcol *, scols, npat);
		}
	}

	/* If we're resuming a chartread, fill in all the patches that */
	/* have been read. */
	if (doresume) {
		cgats *rcg;                 /* output cgats structure */
		int nrpat;					/* Number of resumed patches */
		int lix;					/* Patch location index */
		int islab = 0;				/* nz if Lab, z if XYZ */
		int cieix[3];				/* CIE value indexes */
		int hasspec = 0;			/* nz if has spectral */
		xspect sp;					/* Parameters of spectrum */
		int spi[XSPECT_MAX_BANDS];	/* CGATS indexes for each wavelength */
		char *fname[2][3] = { { "XYZ_X", "XYZ_Y", "XYZ_Z" },
		                      { "LAB_L", "LAB_A", "LAB_B" } };
		int k, ii;
		char buf[200];

		/* Open and look at the .ti3 profile patches file */
		rcg = new_cgats();			/* Create a CGATS structure */
		rcg->add_other(rcg, "CTI3"); 	/* our special input type is Calibration Target Information 3 */
		rcg->add_other(rcg, "CAL"); 	/* our special device Calibration state */
	
		if (rcg->read_name(rcg, outname))
			error("Unable to read chart being resumed '%s' : %s",outname, rcg->e.m);
	
		if (rcg->ntables == 0 || rcg->t[0].tt != tt_other || rcg->t[0].oi != 0)
			error ("Resumed file '%s' isn't a CTI3 format file",outname);
		if (rcg->ntables < 1)
			error ("Resumed file '%s' doesn't contain at least one table",outname);
	
		if ((lix = rcg->find_field(rcg, 0, "SAMPLE_LOC")) < 0)
			error ("Resumed file '%s' doesn't contain SAMPLE_LOC field",outname);
		if (rcg->t[0].ftype[lix] != cs_t)
			error("Field SAMPLE_LOC is wrong type - corrupted file ?");

		/* Get the CIE field indexes */
		if (rcg->find_field(rcg, 0, "LAB_L") >= 0)
			islab = 1;
			
		for (j = 0; j < 3; j++) {
			if ((cieix[j] = rcg->find_field(rcg, 0, fname[islab][j])) < 0)
				error("Input file doesn't contain field %s",fname[islab][j]);
			if (rcg->t[0].ftype[cieix[j]] != r_t)
				error("Field %s is wrong type - corrupted file ?",fname[islab][j]);
		} 
	
		if ((ii = rcg->find_kword(rcg, 0, "SPECTRAL_BANDS")) >= 0) {
			hasspec = 1;
			sp.spec_n = atoi(rcg->t[0].kdata[ii]);
			if ((ii = rcg->find_kword(rcg, 0, "SPECTRAL_START_NM")) < 0)
				error ("Resumed file '%s' doesn't contain keyword SPECTRAL_START_NM",outname);
			sp.spec_wl_short = atof(rcg->t[0].kdata[ii]);
			if ((ii = rcg->find_kword(rcg, 0, "SPECTRAL_END_NM")) < 0)
				error ("Resumed file '%s' doesn't contain keyword SPECTRAL_END_NM",outname);
			sp.spec_wl_long = atof(rcg->t[0].kdata[ii]);
	
			/* Find the fields for spectral values */
			for (j = 0; j < sp.spec_n; j++) {
				int nm;
		
				/* Compute nearest integer wavelength */
				nm = (int)(sp.spec_wl_short + ((double)j/(sp.spec_n-1.0))
				            * (sp.spec_wl_long - sp.spec_wl_short) + 0.5);
				
				sprintf(buf,"SPEC_%03d",nm);
	
				if ((spi[j] = rcg->find_field(rcg, 0, buf)) < 0)
					error("Resumed file '%s' doesn't contain field %s",outname,buf);

				if (rcg->t[0].ftype[spi[j]] != r_t)
					error("Field %s is wrong type - expect float",buf);
			}
		}

		nrpat = rcg->t[0].nsets;

		/* Now see if we can match the previously read patches. */
		/* We'll use the patch location to do this. */
		for (i = 0; i < runpat; i++) {
			int k;
			for (k = 0; k < nrpat; k++) {
				if (strcmp(cols[i].loc, ((char *)rcg->t[0].fdata[k][lix])) == 0)
					break;
			}
			if (k >= nrpat)
				continue;
		
#ifdef DEBUG
			printf("Recovering patch '%s' value from .ti3 file\n",cols[i].loc);
#endif
			cols[i].XYZ[0] = *((double *)rcg->t[0].fdata[k][cieix[0]]);
			cols[i].XYZ[1] = *((double *)rcg->t[0].fdata[k][cieix[1]]);
			cols[i].XYZ[2] = *((double *)rcg->t[0].fdata[k][cieix[2]]);
			if (islab) {
				icmLab2XYZ(&icmD50, cols[i].XYZ, cols[i].XYZ);
				cols[i].XYZ[0] *= 100.0;
				cols[i].XYZ[1] *= 100.0;
				cols[i].XYZ[2] *= 100.0;
			}
			if (hasspec) {
				cols[i].sp.spec_n = sp.spec_n;
				cols[i].sp.spec_wl_short = sp.spec_wl_short;
				cols[i].sp.spec_wl_long = sp.spec_wl_long;
				for (j = 0; j < sp.spec_n; j++)
					cols[i].sp.spec[j] = *((double *)rcg->t[0].fdata[k][spi[j]]);
			}
			cols[i].rr = 1;
		}
		rcg->del(rcg);
	}

	/* We can't fiddle white point with spectral data, */
	/* so turn spectral off for display with white point relative. */
	if (displ == 2 || displ == 3) {
		spectral = 0;

		/* Check that there is a white patch, so that we can compute Y relative */
		/* Read all the test patches in */
		if (nmask != ICX_RGB)
			error("Don't know how to handle non-RGB display space");

		for (wpat = 0; wpat < npat; wpat++) {
			if (cols[wpat].dev[0] > 0.9999999 && 
			    cols[wpat].dev[1] > 0.9999999 && 
			    cols[wpat].dev[2] > 0.9999999) {
				break;
			}
		}
		if (wpat >= npat) {	/* Create a white patch */
			error("Can't compute white Y relative display values without a white test patch");
		}
	}

#ifdef CQ_FAKE_USB_TEST
	if (0) {	/* tests only: the fake USB layer needs no port */
#else
	if (!xtern && !cq_replay_active()) {	/* CHROMIQ_EXT: replay needs no hardware */
#endif
		if ((icmps = new_icompaths(g_log)) == NULL)
			error("Finding instrument paths failed");
		if ((ipath = icmps->get_path(icmps, comport)) == NULL)
			error("No instrument at port %d",comport);
	}

	/* CHROMIQ_EXT: arm the autosave context, work out per-row auto-ID
	 * eligibility (F7-R), and describe the whole session to the GUI. */
	if (cq_json || cq_autosave) {
		cq_sctx.enabled = 1;
		cq_sctx.atype   = &atype;
		cq_sctx.displ   = displ;
		cq_sctx.trans   = trans;
		cq_sctx.ucalstd = &ucalstd;
		cq_sctx.fe      = fe;
		cq_sctx.dolab   = dolab;
		cq_sctx.npat    = npat;
		cq_sctx.nchan   = nchan;
		cq_sctx.cols    = cols;
		cq_sctx.wpat    = wpat;
		cq_sctx.outname = outname;
		cq_sctx.ocg     = ocg;
	}
	if (cq_json) {
		int ri, acc, six;
		/* THE PATH MUST BE ESCAPED, and on Windows it is not optional.
		 *
		 * A Windows chart path is C:\Users\... — every backslash starts a JSON
		 * escape, and \U is not one, so the parser rejects the whole line and
		 * the session_start event is silently lost on EVERY measurement. What
		 * goes with it is the strip map and the patch count, which is why the
		 * Windows run saw an empty strip map and no total. macOS and Linux
		 * never showed it because their paths have no backslashes; a path with
		 * a quote in it would have broken there too.
		 *
		 * Sized for the absolute worst case rather than the likely one: a
		 * quote or backslash costs 2 bytes out per byte in, a control
		 * character 6. cq_json_escape truncates rather than overruns if a
		 * buffer is short, but a silently shortened path is the same class of
		 * fault as the one being fixed, so leave it no room to happen. */
		char cesc[6 * (MAXNAMEL + 16) + 8];
		cq_compute_row_eligibility(scols, stipa, totpa);
		cq_json_escape(cesc, sizeof(cesc), inname);
		cq_out_lock();		/* #202: one whole line, see cq_emit_raw */
		fprintf(stdout,
		        "\n{\"event\":\"session_start\",\"chart\":\"%s\",\"randomised\":%s,"
		        "\"file_as\":true,"	/* CHROMIQ_EXT: {"cmd":"file_as"} is understood */
		        "\"file_as_keeps_earlier\":true,"	/* ...with "earlier":"keep" (2026-10-21) */
		        "\"hold_after\":true,"	/* the pause between pages (2026-10-23) */
		        "\"hold_here\":true,"	/* {"cmd":"hold"} at a strip menu (2026-10-23) */
		        "\"hold_here_patch\":true,"	/* ...and at the patch menu (agent 33) */
		        "\"turn\":true,"	/* {"cmd":"turn"}: turn a strip round (R2, 4.3.39) */
		        "\"patches\":%d,\"steps_per_pass\":%d,\"strips\":[",
		        cesc, rand ? "true" : "false", npat, stipa);
		for (ri = 0, acc = 0, six = 0; ri < totpa; ri++) {
			char *lab = paix->aix(paix, ri);
			while (pis[six] != 0 && acc + pis[six] <= ri) {
				acc += pis[six];
				six++;
			}
			fprintf(stdout,
			        "%s{\"strip\":\"%s\",\"sheet\":%d,\"read\":%s,"
			        "\"verifiable\":%s}",
			        ri > 0 ? "," : "", lab != NULL ? lab : "?", six + 1,
			        scols[ri * stipa]->rr ? "true" : "false",
			        (rand || cq_elig(ri)) ? "true" : "false");
			if (lab != NULL)
				free(lab);
		}
		fprintf(stdout, "]}\n");
		fflush(stdout);
		cq_out_unlock();
	}

	/* Read all of the strips in */
	if (read_strips(itype, scols, &atype, npat, totpa, stipa, pis, paix,
	                saix, ixord, rstart, rand, hex, ipath, fc, plen, glen, tlen,
	                trans, emis, displ, ditype, fe, scalstd, &ucalstd, nocal, disbidi, highres,
		            ccxxname, obType, custObserver,
	                scan_tol, pbypatch, xtern, spectral, uvmode, accurate_expd,
	                emit_warnings, doplot,
		            g_log) == 0) {

		/* And save the result */
		save_ti3(atype, displ, trans, ucalstd, fe, dolab, npat, nchan, cols, wpat, outname, ocg);
		cq_cond_write(outname);	/* CHROMIQ_EXT: M0/M1/M2 (Beta), after the main file */
		cq_cond_commit();		/* CHROMIQ_EXT: the main is in place */
		cq_emit_simple("done");		/* CHROMIQ_EXT */
	}

	free(scols);
	if (icmps != NULL)
		icmps->del(icmps);
	free(pis);
	saix->del(saix);
	paix->del(paix);
	if (cq_legacy_loci != NULL)
		free(cq_legacy_loci);
	free(cols);
	ocg->del(ocg);		/* Clean up */
	icg->del(icg);		/* Clean up */

	return 0;
}




