/* The ORIGINAL ArgyllCMS chartread with a simulated instrument (4.3.126).
 *
 * ../../instlib/chartread.c.orig is ArgyllCMS 3.5.0's own spectro/chartread.c,
 * byte for byte. It is included below unchanged; only the two functions that
 * look for an instrument and open it are renamed, so it gets the simulated one
 * at the end of this file. Every prompt, every key and the writing of the .ti3
 * are therefore ArgyllCMS's own code, which a terminal in place of an
 * instrument could never prove (tests/test_4426_stock_esc_keeps_readings.py).
 *
 * Environment (tests only):
 *   CQ_SIM_SCRIPT   the readings: "STRIP A" and then one "X Y Z" line a patch
 *                   (tests/helpers/replay_tools.py, write_replay_script)
 *   CQ_SIM_PLAN     what the reads give, in order, separated by commas: ok,
 *                   misread, coms, cal, config, other, as:B (strip B's values)
 *                   and white (one patch far off). After the last one: ok.
 *   CQ_SIM_CAL      what calibrations give, in order: ok or fail. After the
 *                   last one: ok.
 *   CQ_SIM_CAL_DIAL=1  the calibration is a position of the sensor, as on a
 *                   ColorMunki (ChromIQ has a window for that prompt).
 *   CQ_SIM_START_CAL=1  a calibration is needed at the start, too.
 *   CQ_SIM_SCAN_MS, CQ_SIM_CAL_MS  how long a read and a calibration take. The
 *                   keyboard is not looked at meanwhile, so a key pressed then
 *                   waits, or is lost where chartread empties its buffer.
 *   CQ_SIM_BUTTON   a path: when the file appears the instrument's button was
 *                   pressed (the file is removed). Keys start a read too, by
 *                   chartread's own rules: strip by strip every key that is no
 *                   command of its menu, patch by patch only Return and space.
 *
 *   CQ_SIM_SPLIT    words of chartread's own output: whenever it prints them,
 *                   it stops for CQ_SIM_SPLIT_MS (default 300) in their middle.
 *
 * Never part of a shipped build. AGPL-3.0, see ../../instlib/License.txt. */

#define new_inst      cq_sim_new_inst
#define new_icompaths cq_sim_new_icompaths
#include <stdarg.h>
#include <stdio.h>
static int sim_printf(const char *fmt, ...);
#define printf sim_printf
#include "../../instlib/chartread.c.orig"
/* its calibration prompts, compiled here so that they can be split as well */
#include "../../instlib/instappsup.c"
#undef printf

#include <unistd.h>

/* chartread's output, as a loaded computer can deliver it: in two pieces */
static int sim_printf(const char *fmt, ...) {
	char buf[8192];
	const char *w = getenv("CQ_SIM_SPLIT"), *ms = getenv("CQ_SIM_SPLIT_MS");
	char *at;
	int n;
	va_list ap;
	va_start(ap, fmt);
	n = vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	if (w != NULL && *w != '\0' && (at = strstr(buf, w)) != NULL) {
		at += strlen(w)/2;
		fwrite(buf, 1, (size_t)(at - buf), stdout);
		fflush(stdout);
		msec_sleep(ms != NULL ? (unsigned int)atoi(ms) : 300);
		fputs(at, stdout);
		fflush(stdout);
	} else
		fputs(buf, stdout);
	return n;
}

#define SIM_STRIPS 256
#define SIM_STEPS  128

typedef struct { INST_OBJ_BASE } sim_inst;

static struct { char label[8]; int n; double xyz[SIM_STEPS][3]; } sim_strip[SIM_STRIPS];
static int sim_nstrips = 0, sim_spot = 0, sim_needs = 0;
static char sim_plan[512], sim_cals[128];

/* a read or a calibration takes its time */
static void sim_takes(const char *name) {
	const char *e = getenv(name);
	if (e != NULL)
		msec_sleep((unsigned int)atoi(e));
}

/* the next word of a comma separated plan; "ok" when it is used up */
static void sim_next(char *plan, char *out, size_t len) {
	char *c = strchr(plan, ',');
	size_t n = c != NULL ? (size_t)(c - plan) : strlen(plan);
	if (n >= len)
		n = len - 1;
	memcpy(out, plan, n);
	out[n] = '\0';
	if (c != NULL)
		memmove(plan, c + 1, strlen(c + 1) + 1);
	else
		plan[0] = '\0';
	if (out[0] == '\0')
		strcpy(out, "ok");
}

static void sim_load(void) {
	const char *e;
	char line[512];
	FILE *fp;
	if ((e = getenv("CQ_SIM_PLAN")) != NULL)
		strncpy(sim_plan, e, sizeof(sim_plan) - 1);
	if ((e = getenv("CQ_SIM_CAL")) != NULL)
		strncpy(sim_cals, e, sizeof(sim_cals) - 1);
	sim_needs = getenv("CQ_SIM_START_CAL") != NULL;
	if ((e = getenv("CQ_SIM_SCRIPT")) == NULL || (fp = fopen(e, "r")) == NULL)
		error("stock_chartread_sim: no CQ_SIM_SCRIPT");
	while (fgets(line, sizeof(line), fp) != NULL) {
		double x, y, z;
		char lab[8];
		if (sscanf(line, "STRIP %7s", lab) == 1 && sim_nstrips < SIM_STRIPS)
			strcpy(sim_strip[sim_nstrips++].label, lab);
		else if (sim_nstrips > 0 && sscanf(line, "%lf %lf %lf", &x, &y, &z) == 3
		      && sim_strip[sim_nstrips-1].n < SIM_STEPS) {
			double *v = sim_strip[sim_nstrips-1].xyz[sim_strip[sim_nstrips-1].n++];
			v[0] = x; v[1] = y; v[2] = z;
		}
	}
	fclose(fp);
}

/* wait as a driver does: the keyboard through the uicallback, or the button */
static inst_code sim_wait(inst *p) {
	const char *button = getenv("CQ_SIM_BUTTON");
	for (;;) {
		inst_code ev = inst_ok;
		if (p->uicallback != NULL)
			ev = p->uicallback(p->uic_cntx, inst_armed);
		if (ev == inst_user_abort)
			return ev;
		if (ev == inst_user_trig || (button != NULL && unlink(button) == 0)) {
			if (p->uicallback != NULL)
				p->uicallback(p->uic_cntx, inst_triggered);
			sim_takes("CQ_SIM_SCAN_MS");
			return inst_ok;
		}
		msec_sleep(20);
	}
}

static inst_code sim_fault(const char *w) {
	if (strcmp(w, "misread") == 0) return inst_misread;
	if (strcmp(w, "coms") == 0)    return inst_coms_fail;
	if (strcmp(w, "cal") == 0)     return inst_needs_cal;
	if (strcmp(w, "config") == 0)  return inst_wrong_config;
	if (strcmp(w, "other") == 0)   return inst_hardware_fail;
	return inst_ok;
}

static void sim_value(ipatch *v, const double *xyz) {
	memset(v, 0, sizeof(*v));
	memcpy(v->XYZ, xyz, sizeof(v->XYZ));
	v->XYZ_v = 1;
	v->mtype = inst_mrt_reflective;
}

static inst_code sim_read_strip(inst *p, char *name, int npatch, char *pname,
	int sguide, double pwid, double gwid, double twid, ipatch *vals) {
	char w[32];
	const char *lab = pname;
	inst_code ev;
	int s, i;
	if ((ev = sim_wait(p)) != inst_ok)
		return ev;
	sim_next(sim_plan, w, sizeof(w));
	if ((ev = sim_fault(w)) != inst_ok)
		return ev;
	if (strncmp(w, "as:", 3) == 0)
		lab = w + 3;
	for (s = 0; s < sim_nstrips; s++)
		if (strcmp(sim_strip[s].label, lab) == 0)
			break;
	if (s >= sim_nstrips || sim_strip[s].n < npatch)
		return inst_misread;
	for (i = 0; i < npatch; i++)
		sim_value(&vals[i], sim_strip[s].xyz[i]);
	if (strcmp(w, "white") == 0) {
		/* the darkest patch reads far too bright: right strip, one patch far off */
		static const double white[3] = { 190.0, 200.0, 160.0 };
		int d = 0;
		for (i = 1; i < npatch; i++)
			if (vals[i].XYZ[1] < vals[d].XYZ[1])
				d = i;
		sim_value(&vals[d], white);
	}
	return inst_ok;
}

static inst_code sim_read_sample(inst *p, char *name, ipatch *val,
	instClamping clamp) {
	char w[32];
	inst_code ev;
	int s, i;
	if ((ev = sim_wait(p)) != inst_ok)
		return ev;
	sim_next(sim_plan, w, sizeof(w));
	if ((ev = sim_fault(w)) != inst_ok)
		return ev;
	for (i = sim_spot++, s = 0; s < sim_nstrips && i >= sim_strip[s].n; s++)
		i -= sim_strip[s].n;
	if (s >= sim_nstrips)
		s = i = 0;
	sim_value(val, sim_strip[s].xyz[i]);
	return inst_ok;
}

static inst_code sim_init_coms(inst *p, baud_rate br, flow_control fc, double t) {
	p->gotcoms = 1;
	return inst_ok;
}
static inst_code sim_init_inst(inst *p) { p->inited = 1; return inst_ok; }
static instType sim_get_itype(inst *p) { return instI1Pro; }
static char *sim_serial(inst *p) { return "sim"; }
static void sim_caps(inst *p, inst_mode *c1, inst2_capability *c2, inst3_capability *c3) {
	if (c1 != NULL)
		*c1 = inst_mode_ref_strip | inst_mode_ref_spot | inst_mode_reflection
		    | inst_mode_colorimeter;
	if (c2 != NULL)
		*c2 = inst2_user_trig | inst2_user_switch_trig | inst2_bidi_scan;
	if (c3 != NULL)
		*c3 = inst3_none;
}
static inst_code sim_check_mode(inst *p, inst_mode m) {
	return IMODETST(m, inst_mode_ref_strip) || IMODETST(m, inst_mode_ref_spot)
	       ? inst_ok : inst_unsupported;
}
static inst_code sim_set_mode(inst *p, inst_mode m) { return inst_ok; }
static inst_code sim_opt(inst *p, inst_opt_type m, ...) {
	return m == inst_opt_get_xcalstd ? inst_unsupported : inst_ok;
}
static inst_cal_type sim_needs_cal(inst *p) {
	return sim_needs ? inst_calt_ref_white : inst_calt_none;
}
static inst_code sim_calibrate(inst *p, inst_cal_type *calt, inst_cal_cond *calc,
	inst_calc_id_type *idtype, char id[CALIDLEN]) {
	char w[16];
	inst_cal_cond want = getenv("CQ_SIM_CAL_DIAL") != NULL ? inst_calc_man_cal_smode
	                                                       : inst_calc_man_ref_white;
	/* as the i1Pro and ColorMunki drivers: asked for once, and after a failure
	 * the retry measures at once */
	if ((*calc & inst_calc_cond_mask) != want) {
		strcpy(id, "sim");
		*calc = want;
		return inst_cal_setup;
	}
	sim_takes("CQ_SIM_CAL_MS");
	sim_next(sim_cals, w, sizeof(w));
	if (strcmp(w, "fail") == 0)
		return inst_hardware_fail;
	sim_needs = 0;
	*calt = inst_calt_none;
	*calc = inst_calc_none;
	return inst_ok;
}
static void sim_set_uicb(inst *p, inst_code (*cb)(void *, inst_ui_purp), void *cx) {
	p->uicallback = cb;
	p->uic_cntx = cx;
}
static void sim_set_evcb(inst *p, void (*cb)(void *, inst_event_type), void *cx) {
	p->eventcallback = cb;
	p->event_cntx = cx;
}
static char *sim_interp(inst *p, inst_code ec) { return "Simulated fault"; }
static char *sim_interp2(inst *p, int ec) { return "simulated"; }
static int sim_scomerr(inst *p) { return 0; }
static void sim_del(inst *p) {
	if (p->log != NULL)
		del_a1log(p->log);
	free(p);
}

static icom_type sim_port(struct _icoms *p) { return icomt_usb; }
static icoms sim_icom;

inst *cq_sim_new_inst(icompath *path, int nocoms, a1log *log,
	inst_code (*uicallback)(void *cntx, inst_ui_purp purp), void *cntx) {
	inst *p = (inst *)calloc(1, sizeof(sim_inst));
	if (p == NULL)
		return NULL;
	sim_load();
	p->log = new_a1log_d(log);
	p->init_coms = sim_init_coms;
	p->init_inst = sim_init_inst;
	p->get_itype = sim_get_itype;
	p->get_serial_no = sim_serial;
	p->capabilities = sim_caps;
	p->check_mode = sim_check_mode;
	p->set_mode = sim_set_mode;
	p->get_set_opt = sim_opt;
	p->needs_calibration = sim_needs_cal;
	p->calibrate = sim_calibrate;
	p->set_uicallback = sim_set_uicb;
	p->set_event_callback = sim_set_evcb;
	p->inst_interp_error = sim_interp;
	p->interp_error = sim_interp2;
	p->read_strip = sim_read_strip;
	p->read_sample = sim_read_sample;
	p->last_scomerr = sim_scomerr;
	p->del = sim_del;
	p->dtype = instI1Pro;
	sim_icom.port_type = sim_port;
	sim_icom.port_attr = sim_port;
	p->icom = &sim_icom;
	inst_set_uicallback(p);			/* DUIH_FUNC_AND_CONTEXT, as new_inst() */
	return p;
}

/* No USB and no serial port is looked at: port 1 is the simulated one. */
static icompath sim_path;
static icompath *sim_get_path(struct _icompaths *p, int port) { return &sim_path; }
static void sim_paths_del(struct _icompaths *p) { free(p); }
icompaths *cq_sim_new_icompaths(a1log *log) {
	icompaths *p = (icompaths *)calloc(1, sizeof(icompaths));
	if (p != NULL) {
		p->get_path = sim_get_path;
		p->del = sim_paths_del;
	}
	return p;
}
