/* CHROMIQ_EXT: the X-Rite i1Pro 2 dual scan, the helper's side of the
 * instrument part (2026-11-18, step 2). Included ONCE by chromiq_chartread.c
 * (it uses that file's conditions record and event functions); the driver's
 * side is native/instlib/cq_i1pro2_dual.h, its API cq_dual.h.
 *
 * Nothing here runs unless a session was started with --dual-scale and
 * --condition-dir on a REAL i1Pro 2 that can do it (cq_dd_start); a replay
 * keeps the step-1 path (chromiq_replay.c).
 *
 * (a) After every successful calibration the tile is read with the UV LED
 *     at the calibration's own integration (cq_dd_after_cal); the result is
 *     checked by the arithmetic's own rules (chromiq_dualscan.c: tables, the
 *     UV LED lit) and reported as one event.
 * (b) A spot reading: the lamp reading as always, then the UV half on the
 *     same patch (one unit: either failing = the patch again).
 * (c) A hand strip: the lamp pass (ruler start) as always, then the helper
 *     asks for the UV pass itself (event dual_pass) and reads it (ruler
 *     end), each pass with its own verdict. The UV pass is asked for only
 *     when the lamp pass counted readings in a ruler stream that still runs
 *     (i1pro2_cq_dual_uv_pass_ready); otherwise its trigger could not carry
 *     "ruler end" (0x0201, never recorded), so M1 / M2 end for the session
 *     and M0 goes on (safety review 2026-11-18, M2). The UV pass is cut into
 *     the lamp pass's patches by the ruler (cq_dual_cut, with the travel and
 *     alignment gates) and must then be proved to belong to the strip
 *     (cq_dual_pairing, the twin of workflow/dual_scan/pairing.py; safety
 *     review M1: a pass over the neighbouring row passes every ruler gate).
 *     A UV pass longer than CQ_DUAL_MAX_UV_READINGS is refused whole (S3).
 *     A pass that fails makes the strip a misread: both passes are read
 *     again (on the instrument a UV pass can only be lined up with the lamp
 *     pass of the same ruler stream: the recorded wire has no other form;
 *     provisional for the first Beta, docs/design/i1pro2_dual_scan.md).
 *     While the UV pass is due nothing leaves its wait but the press, since
 *     4.3.72: a Stop, an End measurement or any other such key is KEPT until
 *     the press has closed the ruler stream (event dual_press_to_end) and is
 *     acted on after it; with no press within CQ_DD_END_PRESS_MS the wait is
 *     left anyway (event dual_end_without_press: the app asks for a replug).
 * M1 / M2 go through the driver's own output conversion, exactly as M0.
 *
 * AGPL-3.0 - see ../instlib/License.txt. */

int i1pro2_cq_ruler_take(void *pp, void *vout);	/* the ruler check's record (cq_ruler.h) */
int i1pro2_cq_ruler_firmware(void *pp);	/* read at the open; nothing sent */

static struct {
	int on;					/* a real i1Pro 2 dual session */
	inst *it;
	cq_dual_cal cal;		/* kA / kD from the EEPROM; W / T / E from the last tile reading */
	int cal_ok;				/* the last calibration gave a usable dual calibration */
	int cal_scan;			/* ... made for scans (1) or spot readings (0) */
	const char *cal_why;	/* why not (a reason id of workflow/dual_scan/reasons.py) */
	int n;					/* patches of the last reading with M1 / M2 */
	cq_cx3 *vx;
	int vx_cap;
	const char *why;		/* why the last reading has none */
	/* 4.3.49: a strip the last calibration cannot give M1 / M2 for is read
	 * as a plain lamp scan (uncal: why, set by the strip loop) and refused
	 * ONCE per calibration with "calibrate again"; read again without a new
	 * calibration it is kept as M0 and M1 / M2 end (the way out) */
	const char *uncal;
	int cal_asked;
	/* 2026-12-28: the strip was refused ONLY because its UV pass could not be lined
	 * up, so its lamp pass is good and the person may keep it as M0 (can_keep);
	 * they did (keep_m0: cq_cond_file files the strip without M1 / M2) */
	int can_keep, keep_m0;
} cq_dd;

/* 4.3.115 (issue 226): the dual_calibration event's "rule" and, for refused
 * factory tables, their values: cq_dual_cal_detail (chromiq_dualscan.c, the
 * same for the i1iO table's tdual_calibration). Factory data only. */
static void cq_dd_cal_detail(char *buf, size_t n, const char *why) {
	cq_dual_cal_detail(&cq_dd.cal, why, buf, n);
}

/* in cq_cond_for_session: NULL when this real i1Pro 2 can do it, else why */
static const char *cq_dd_start(inst *it) {
	int na, j;
	memset(&cq_dd.cal, 0, sizeof(cq_dd.cal));
	cq_dd.on = 0;
	cq_dd.cal_ok = 0;
	cq_dd.cal_why = "no_dual_calibration";
	cq_dd.uncal = NULL;
	cq_dd.cal_asked = 0;
	na = i1pro2_cq_dual_options(it, 1, cq_dd.cal.kA, cq_dd.cal.kD);
	switch (na) {
	case CQ_DUAL_NA_OK: break;
	case CQ_DUAL_NA_NO_UV_LED:
	case CQ_DUAL_NA_NO_TABLES: return "dual_no_uv_tables";
	case CQ_DUAL_NA_HIGHRES: return "dual_high_resolution";
	default: return "dual_not_available";
	}
	cq_dd.cal.nb = CQ_DUAL_NB;
	cq_dd.cal.wl_short = 380.0;
	cq_dd.cal.wl_long = 730.0;
	for (j = 0; j < CQ_DUAL_NB; j++)
		cq_dd.cal.W[j] = cq_dd.cal.E[j] = 1.0;	/* until a dual calibration */
	cq_dd.it = it;
	cq_dd.on = 1;
	/* THE i1iO 2 TABLE (--dual-table, 2026-11-18): every row is read by a
	 * reader of its own under -N, with the white ArgyllCMS restored; the
	 * dual tile kept for exactly that white is taken up again (it reads
	 * nothing). The hand path never passes --dual-table: unchanged. */
	if (cq_dual_table && cq_dd_nocal) {
		cq_dual_tile t;
		const char *why, *rwhy, *rdet = NULL;
		char rdet_esc[200], detail[1600];
		double wl = 0.0;	/* 2026-11-29 (item 49): this reader's wavelength offset */
		(void)i1pro2_cq_wl_nm(it, &wl);
		if (i1pro2_cq_dual_tile_restore(it, &t, wl)) {
			for (j = 0; j < CQ_DUAL_NB; j++) {
				cq_dd.cal.W[j] = t.W[j];
				cq_dd.cal.T[j] = t.T[j];
				cq_dd.cal.E[j] = t.E[j];
			}
			cq_dd.cal.have_uv_tile = 1;
			cq_dd.cal.cal_lamp_clocks = t.lamp_clocks;
			cq_dd.cal.cal_uv_clocks = t.uv_clocks;
			cq_dd.cal_scan = t.mode_scan;
			why = cq_dual_check(&cq_dd.cal);
			cq_dd.cal_ok = why == NULL;
			cq_dd.cal_why = why != NULL ? why : "";
		}
		/* the same event as after a calibration (volts -1: nothing was read);
		 * 2026-11-24: plus why a kept tile was not taken up (reporting only) */
		rwhy = i1pro2_cq_dual_tile_restore_why(&rdet);
		cq_json_escape(rdet_esc, sizeof(rdet_esc), rdet != NULL ? rdet : "");
		/* 4.3.115: which rule refused, and the tables when they were refused */
		cq_dd_cal_detail(detail, sizeof(detail), cq_dd.cal_ok ? ""
		                 : (cq_dd.cal.have_uv_tile ? cq_dd.cal_why : ""));
		cq_emit_raw("{\"event\":\"dual_calibration\",\"ok\":%s,\"why\":\"%s\",\"mode\":\"%s\","
		            "\"lamp_clocks\":%d,\"uv_clocks\":%d,\"volts\":[-1,-1],\"driver\":0,"
		            "\"restore\":\"%s\",\"restore_detail\":\"%s\"%s}",
		            cq_dd.cal_ok ? "true" : "false",
		            cq_dd.cal_ok ? "" : (cq_dd.cal.have_uv_tile ? cq_dd.cal_why : "no_dual_calibration"),
		            cq_dd.cal_scan ? "scan" : "spot", cq_dd.cal.cal_lamp_clocks,
		            cq_dd.cal.cal_uv_clocks, rwhy != NULL ? rwhy : "", rdet_esc, detail);
	}
	return NULL;
}

/* (a) the dual calibration: right after every successful calibration */
static void cq_dd_after_cal(inst *p) {
	cq_dual_tile t;
	const char *why = NULL;
	char detail[1600];
	int ev, j;
	if (!cq_dd.on || p != cq_dd.it)
		return;
	cq_dd.cal_ok = 0;
	cq_dd.cal.have_uv_tile = 0;
	cq_dd.cal_asked = 0;		/* a new calibration: asked again if it cannot count either */
	ev = i1pro2_cq_dual_tile(p, &t);
	/* 4.3.133: the ready light again. ArgyllCMS's calibration ended with it
	 * (i1pro.c), the tile's own reading above then switched it off as every
	 * calibration reading does, and the instrument stayed dark until the first
	 * strip. The same call, the same program (PULSE, 0xD6 + bytes on 0x03) and
	 * the same guards as there: only with the lights in use, only when they are
	 * off, never while a trigger is still to be sent. The next trigger waits
	 * the quiet time from its end (RULE B). Not after a reading that failed:
	 * nothing more is sent to an instrument that has just not answered. */
	if (ev == 0)
		i1pro2_cq_lights_ready(p);
	if (ev != 0 || !t.ok)
		why = "no_dual_calibration";
	else {
		for (j = 0; j < CQ_DUAL_NB; j++) {
			cq_dd.cal.W[j] = t.W[j];
			cq_dd.cal.T[j] = t.T[j];
			cq_dd.cal.E[j] = t.E[j];
		}
		cq_dd.cal.have_uv_tile = 1;
		cq_dd.cal.cal_lamp_clocks = t.lamp_clocks;
		cq_dd.cal.cal_uv_clocks = t.uv_clocks;
		cq_dd.cal_scan = t.mode_scan;
		why = cq_dual_check(&cq_dd.cal);		/* the tables, the UV LED lit (uv_tile_dark) */
	}
	cq_dd.cal_ok = why == NULL;
	cq_dd.cal_why = why != NULL ? why : "";
	if (cq_dual_table && cq_dd.cal_ok) {	/* the i1iO 2 table: kept for its rows' readers */
		double wl = 0.0;	/* 2026-11-29 (item 49): with the offset it was read with */
		(void)i1pro2_cq_wl_nm(p, &wl);
		(void)i1pro2_cq_dual_tile_save(p, &t, wl);
	}
	/* 4.3.115 (issue 226): which rule refused, and the factory tables when they
	 * were refused (cq_dd_cal_detail: factory data only, no identifier). Only
	 * the tile's own reading was checked when the tile was read (have_uv_tile);
	 * a tile reading that failed has no rule beyond its reason. */
	cq_dd_cal_detail(detail, sizeof(detail), cq_dd.cal.have_uv_tile ? why : NULL);
	cq_emit_raw("{\"event\":\"dual_calibration\",\"ok\":%s,\"why\":\"%s\",\"mode\":\"%s\","
	            "\"lamp_clocks\":%d,\"uv_clocks\":%d,\"volts\":[%d,%d],\"driver\":%d%s}",
	            cq_dd.cal_ok ? "true" : "false", why != NULL ? why : "",
	            t.mode_scan ? "scan" : "spot", t.lamp_clocks, t.uv_clocks,
	            t.volts_before, t.volts_after, ev, detail);
}

/* A failure of the PASS (read it again) rather than of the session (the
 * calibration, the ruler sensor, the arithmetic's inputs: M1 / M2 end for
 * the session, M0 goes on). */
static int cq_dd_pass_level(const char *why) {
	static const char *pass[] = { "lamp", "uv_pass_missing", "uv_pass_short",
	                              "uv_pass_stalled", "uv_pass_too_fast",
	                              "uv_pass_misaligned", "uv_pass_shifted", "uv_pass_count", "no_ruler",
	                              "uv_pass_not_lined_up",
	                              "uv_pass_wrong_strip", "uv_pass_no_uv_light",
	                              "uv_pass_too_long", "uv_spot_failed", NULL };
	int i;
	for (i = 0; why != NULL && pass[i] != NULL; i++)
		if (strcmp(why, pass[i]) == 0)
			return 1;
	return 0;
}

static void cq_dd_cal_hook(void *it) {
	cq_dd_after_cal((inst *)it);
}

/* M1 / M2 of n patches into cq_dd.vx, through the driver's conversion */
static const char *cq_dd_compute(const double *L, const double *U, int n, int clamp) {
	ipatch tmp;
	double m1[CQ_DUAL_NB], m2[CQ_DUAL_NB];
	int i;
	if (n > cq_dd.vx_cap) {
		free(cq_dd.vx);
		if ((cq_dd.vx = (cq_cx3 *)calloc((size_t)n, sizeof(cq_cx3))) == NULL) {
			cq_dd.vx_cap = 0;
			return "memory";
		}
		cq_dd.vx_cap = n;
	}
	memset(cq_dd.vx, 0, sizeof(cq_cx3) * (size_t)n);
	for (i = 0; i < n; i++) {
		const char *r = cq_dual_patch(&cq_dd.cal, cq_dual_scale, L + i * CQ_DUAL_NB,
		                              U + i * CQ_DUAL_NB, m1, m2);
		if (r != NULL)
			return r;
		memset(&tmp, 0, sizeof(tmp));
		if (i1pro2_cq_dual_conv(cq_dd.it, &tmp, 1, m1, clamp) != 0
		 || !cq_cx_from_ipatch(&cq_dd.vx[i][1], &tmp))
			return "conversion";
		memset(&tmp, 0, sizeof(tmp));
		if (i1pro2_cq_dual_conv(cq_dd.it, &tmp, 1, m2, clamp) != 0
		 || !cq_cx_from_ipatch(&cq_dd.vx[i][2], &tmp))
			return "conversion";
	}
	cq_dd.n = n;
	return NULL;
}

/* The calibration fits a reading of this mode at these clocks
 * (workflow/dual_scan/storage.calibration_fits, in C). */
static const char *cq_dd_fits(int scan, int clocks) {
	if (!cq_dd.cal.have_uv_tile)
		return "no_dual_calibration";
	if (!cq_dd.cal_ok)
		return cq_dd.cal_why[0] ? cq_dd.cal_why : "no_dual_calibration";
	if (scan != cq_dd.cal_scan)
		return "calibration_mode_changed";
	if (clocks > 0 && cq_dd.cal.cal_uv_clocks > 0 && clocks != cq_dd.cal.cal_uv_clocks)
		return "calibration_mismatch";
	return NULL;
}

/* The window a strip is cut with (third round of 2026-11-21, S1): the
 * narrow one (the span less CQ_DUAL_EDGE_STEPS) ONLY on positions that were
 * lined up; every other way here (nothing clear to line up by, no lamp
 * readings to line up with) gets 4.3.54's central 60 % (edge < 0). */
static double cq_dd_edge(const char *align_state) {
	return align_state != NULL && strcmp(align_state, "lined_up") == 0 ? CQ_DUAL_EDGE_STEPS : -1.0;
}

/* THE PACE OF A HAND DUAL STRIP (after 4.3.54): what the person needs to
 * learn his pace and what the app log keeps for a tester's report. Every
 * number is measured: readings x their integration time (the instrument
 * reads back to back while the button is held), the ruler's travel in
 * COUNTS (its mm scale is not measured for the i1Pro 2, so no mm/s), the
 * readings per patch of both passes, and when the steps happened. */
typedef struct {
	int have;
	int n1, n2, clocks;			/* readings of the lamp / UV pass, clocks per reading */
	double lamp_travel, uv_travel;	/* ruler counts, first to last reading */
	int lamp_dir, uv_dir;			/* +1 up the ruler, -1 down, 0 not moving */
	const int *cells;			/* ArgyllCMS's trimmed lamp cells: readings per patch */
	const int *counts;			/* UV readings per patch (the cut) */
	int npatch;
	int npatch_all;				/* the strip's patches (the harm's "of") */
	double flat_c, flat_w;		/* the alignment gates' measures (-1 not judged) */
	double harm1, harm2;		/* 4.3.118: the window's harm, M1 / M2 dE00 (-1 not judged) */
	int harm_judged;			/* patches judged by it (-1 not asked) */
	const char *harm_by;		/* "harm", "flatness" or "" */
	double align_off, align_rise;	/* the UV pass's measured offset and its sharpness */
	const int *aligned;		/* 4.3.134: readings per patch without the offset, or NULL */
	const char *align_state;
	cq_dual_times t;
} cq_dd_pace;

static int cq_dd_dir(const double *p, int n) {
	if (p == NULL || n < 2 || p[n - 1] == p[0])
		return 0;
	return p[n - 1] > p[0] ? 1 : -1;
}

/* "[a,b,c]" of n ints into a malloc'd string (NULL when there is none) */
static char *cq_dd_list(const int *v, int n) {
	char *b;
	size_t at = 0, cap;
	int i;
	if (v == NULL || n <= 0)
		return NULL;
	cap = (size_t)n * 12 + 4;
	if ((b = (char *)malloc(cap)) == NULL)
		return NULL;
	b[at++] = '[';
	for (i = 0; i < n; i++)
		at += (size_t)snprintf(b + at, cap - at, i ? ",%d" : "%d", v[i]);
	b[at++] = ']';
	b[at] = '\0';
	return b;
}

/* ms of a stamp after the lamp pass's readings were in; -1 when unknown */
static long cq_dd_after(unsigned int stamp, unsigned int base) {
	if (stamp == 0 || base == 0)
		return -1;
	return (long)(int)(stamp - base);
}

/* 4.3.118 (issue 226): the per-patch UV windows of a cut strip for the app
 * log, as the JSON members "edge_steps", "trim", "patches" (the count) and
 * "p": [[lo, hi, n_used, mean_used, sd_used, n_inner, mean_inner, sd_inner],
 * ...] (chromiq_dualscan.h cq_dual_window_stats). Bounded: at most
 * CQ_DD_WIN_MAX patches (then "truncated": true), 4 significant digits, so a
 * strip costs about 60 bytes a patch. NULL when there is nothing to say. */
#define CQ_DD_WIN_MAX 64
static char *cq_dd_windows_json(int npatch, const int (*cells)[2], int n1, const double *lp,
                                int nuv, const double *up, const double *U, double edge) {
	cq_dual_wstat ws[CQ_DD_WIN_MAX];
	int n = npatch < CQ_DD_WIN_MAX ? npatch : CQ_DD_WIN_MAX, got, k;
	size_t cap, at = 0;
	char *b;
	if (npatch <= 0 || cells == NULL || lp == NULL || up == NULL || U == NULL || nuv <= 0)
		return NULL;
	got = cq_dual_window_stats(CQ_DUAL_NB, n, cells, n1, lp, nuv, up, U, edge, CQ_DUAL_TRIM, ws);
	if (got <= 0)
		return NULL;
	cap = (size_t)got * 112 + 128;
	if ((b = (char *)malloc(cap)) == NULL)
		return NULL;
	at += (size_t)snprintf(b + at, cap - at, "\"edge_steps\":%.2f,\"trim\":%.2f,\"patches\":%d,"
	                       "\"truncated\":%s,\"p\":[", edge, (double)CQ_DUAL_TRIM, npatch,
	                       npatch > got ? "true" : "false");
	for (k = 0; k < got && at < cap; k++)
		at += (size_t)snprintf(b + at, cap - at, "%s[%.5g,%.5g,%d,%.4g,%.4g,%d,%.4g,%.4g]",
		                       k ? "," : "", ws[k].lo, ws[k].hi, ws[k].n_used, ws[k].mean_used,
		                       ws[k].sd_used, ws[k].n_inner, ws[k].mean_inner, ws[k].sd_inner);
	if (at + 2 < cap) {
		b[at++] = ']';
		b[at] = '\0';
	} else {
		free(b);
		return NULL;
	}
	return b;
}

/* pairing: "checked", "pairing_not_checked" (too dark to judge: the note) or "" */
static void cq_dd_result(const char *what, const char *strip, const char *why, int nuv,
                         const int *counts, int npatch, const cq_dual_uv *u, const char *pairing,
                         int calibrate, const cq_dd_pace *pc) {
	char sb[64], pace[1536];
	char *lc = NULL, *uc = NULL, *ac = NULL;
	int i, mn = -1;
	cq_json_escape(sb, sizeof(sb), strip != NULL ? strip : "");
	for (i = 0; counts != NULL && i < npatch; i++)
		if (mn < 0 || counts[i] < mn)
			mn = counts[i];
	pace[0] = '\0';
	if (pc != NULL && pc->have) {
		double rs = pc->t.clock_s > 0.0 && pc->clocks > 0 ? pc->clocks * pc->t.clock_s : 0.0;
		unsigned int b = pc->t.lamp_done;
		lc = cq_dd_list(pc->cells, pc->npatch);
		uc = cq_dd_list(pc->counts, pc->npatch);
		ac = cq_dd_list(pc->aligned, pc->npatch_all);
		snprintf(pace, sizeof(pace),
		         ",\"pace\":true,\"need\":%d,\"few\":%d,\"max_few\":%d,\"edge_steps\":%.2f,\"reading_ms\":%.3f,"
		         "\"lamp_readings\":%d,\"lamp_s\":%.2f,\"lamp_travel\":%.0f,\"lamp_dir\":%d,"
		         "\"uv_s\":%.2f,\"uv_travel\":%.0f,\"uv_dir\":%d,"
		         "\"lamp_off_ms\":%ld,\"uv_dark_ms\":%ld,\"uv_trigger_ms\":%ld,\"uv_done_ms\":%ld,"
		         "\"flatness\":%.6g,\"window_flatness\":%.6g,"
		         "\"window_harm_m1\":%.4f,\"window_harm_m2\":%.4f,\"max_window_harm\":%.2f,"
		         "\"window_harm_judged\":%d,\"window_harm_patches\":%d,\"window_rule\":\"%s\","
		         "\"offset_steps\":%.2f,\"offset_rise\":%.3g,\"align\":\"%s\",\"window\":\"%s\"",
		         CQ_DUAL_MIN_UV, CQ_DUAL_FEW_UV, CQ_DUAL_MAX_FEW,
		         cq_dd_edge(pc->align_state), rs * 1000.0,
		         pc->n1, pc->n1 * rs, pc->lamp_travel, pc->lamp_dir,
		         pc->n2 * rs, pc->uv_travel, pc->uv_dir,
		         cq_dd_after(pc->t.lamp_off, b), cq_dd_after(pc->t.uv_dark, b),
		         cq_dd_after(pc->t.uv_trigger, b), cq_dd_after(pc->t.uv_done, b),
		         pc->flat_c == pc->flat_c ? pc->flat_c : -1.0,
		         pc->flat_w == pc->flat_w ? pc->flat_w : -1.0,
		         pc->harm1, pc->harm2, (double)CQ_DUAL_MAX_WINDOW_HARM,
		         pc->harm_judged, pc->npatch_all, pc->harm_by != NULL ? pc->harm_by : "",
		         pc->align_off, pc->align_rise == pc->align_rise && pc->align_rise < 1e6
		         ? pc->align_rise : -1.0, pc->align_state != NULL ? pc->align_state : "",
		         cq_dd_edge(pc->align_state) >= 0.0 ? "span_less_edge" : "central_60");
	}
	cq_emit_raw("{\"event\":\"dual_pass_result\",\"what\":\"%s\",\"strip\":\"%s\",\"ok\":%s,"
	            "\"why\":\"%s\",\"uv_readings\":%d,\"fewest_per_patch\":%d,\"uv_triggers\":%d,"
	            "\"volts\":[%d,%d],\"pairing\":\"%s\",\"calibrate\":%s%s%s%s%s%s%s%s}",
	            what, sb, why == NULL ? "true" : "false", why != NULL ? why : "", nuv, mn,
	            u != NULL ? u->uv_triggers : 0,
	            u != NULL ? u->volts_before : -1, u != NULL ? u->volts_after : -1,
	            pairing != NULL ? pairing : "", calibrate ? "true" : "false", pace,
	            lc != NULL ? ",\"lamp_cells\":" : "", lc != NULL ? lc : "",
	            uc != NULL ? ",\"uv_counts\":" : "", uc != NULL ? uc : "",
	            ac != NULL ? ",\"aligned_counts\":" : "", ac != NULL ? ac : "");
	free(lc);
	free(uc);
	free(ac);
}

/* 4.3.49: the first reading after a calibration that cannot give M1 / M2 is
 * refused (a misread: calibrate again, then read it again); 1 = refused. The
 * next one, read without a new calibration, is kept as M0 and M1 / M2 end. */
static int cq_dd_ask_calibration(void) {
	if (cq_dd.cal_asked)
		return 0;
	cq_dd.cal_asked = 1;
	return 1;
}

/* the reasons a new calibration can mend */
static int cq_dd_cal_reason(const char *why) {
	return why != NULL && (strcmp(why, "no_dual_calibration") == 0
	    || strcmp(why, "uv_tile_dark") == 0 || strcmp(why, "calibration_mismatch") == 0
	    || strcmp(why, "calibration_mode_changed") == 0);
}

/* (b) a spot reading: after read_sample. A failing UV half makes the patch
 * a misread (it is read again, both halves). */
static void cq_dd_spot(inst_code *rv) {
	cq_dual_lamp l;
	cq_dual_uv u;
	const char *why = NULL;
	cq_dd.n = 0;
	cq_dd.why = "record";
	memset(&u, 0, sizeof(u));
	if (!cq_dd.on)
		return;
	if (*rv != inst_ok && (*rv & inst_mask) != inst_user_trig) {
		i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
		return;
	}
	if (!i1pro2_cq_dual_take_lamp(cq_dd.it, &l) || l.n != 1)
		why = "record";
	i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
	if (why == NULL && (why = cq_dd_fits(0, 0)) == NULL) {
		if (i1pro2_cq_dual_spot_uv(cq_dd.it, &u) != 0 || u.n != 1)
			why = "uv_spot_failed";	/* one unit: lamp and UV half again */
		else if ((why = cq_dd_fits(0, u.clocks)) == NULL)
			why = cq_dd_compute(l.L, u.U, 1, l.clamp);
	}
	i1pro2_cq_dual_arm(cq_dd.it, CQ_DUAL_PHASE_OFF);
	{
		int again = cq_dd_cal_reason(why) && cq_dd_ask_calibration();
		cq_dd_result("spot", "", why, u.n, NULL, 0, &u, "", again, NULL);
		free(l.L);
		free(u.U);
		cq_dd.why = why;
		if (why != NULL) {
			cq_dd.n = 0;
			if (again || cq_dd_pass_level(why))
				*rv = inst_misread;	/* one unit: the patch again (after a calibration) */
		}
	}
}

/* Ruler positions of the two passes from the ruler check's record. 4.3.117:
 * zeroed at allocation. cq_dual_window returns 0 WITHOUT writing them when the
 * ruler did not move in a pass's window ("no_ruler"), and the pace fields of
 * the dual_pass_result event (uv_travel, uv_dir, lamp_travel, lamp_dir) still
 * read the first and last value: before, that was uninitialised memory (a
 * log-only field, different from run to run); now it is travel 0, dir 0. */
static int cq_dd_positions(const cq_ruler_rec *r, int n1, int n2, double **lp, double **up) {
	*lp = (double *)calloc((size_t)(n1 > 0 ? n1 : 1), sizeof(double));
	*up = (double *)calloc((size_t)(n2 > 0 ? n2 : 1), sizeof(double));
	if (*lp == NULL || *up == NULL)
		return 0;
	return cq_dual_positions(r->first, r->nch, r->ch_gap, r->ch_code, r->samples,
	                         n1, n2, r->clocks, *lp, *up);
}

/* ---- 4.3.134: THE RULER RECORD OF A HAND DUAL STRIP, FOR THE APP LOG ----
 * One line per strip whose two passes were read, accepted or refused (event
 * "dual_ruler"): the whole ruler stream from the start of the lamp pass to
 * the end of the UV pass, the pause between them included, as ChromIQ's app
 * writes every line of the helper into its log. A tester's UV passes lay 4
 * ruler steps beside their lamp pass now and then; a gap or a jump in this
 * record just after turning round means steps were lost, a smooth record
 * means the instrument or the ruler really moved.
 *
 * NOTHING WAITS FOR IT. cq_dd_strip only hands its buffers over when the
 * strip is decided (it freed them before). The sums and the line are made by
 * a thread of their own, started once the strip's own events are out and the
 * helper waits for the person (cq_dd_rlog_flush: the next strip's prompt, a
 * question's prompt), or at the end of the process. Nothing here is read by
 * anything else, and nothing is sent to the instrument.
 *
 *   "samples"  bytes that came (one 2-bit sample each), "kept" of them behind
 *              the change list, "ms" from the lamp pass's start to the end of
 *              the UV pass's read, "usb_errs" USB errors read on after
 *   "lamp", "uv"  [first, end) sample of each pass's readings, as
 *              cq_dual_positions places them; -1 when the pass has none
 *   "net", "jumps", "changes"  in the lamp pass, between, in the UV pass:
 *              steps counted, changes of two codes at once (not legal: at
 *              least one was missed), changes of the code
 *   "thirds"   the UV pass's offset (cq_dual_align, as "offset_steps" of
 *              dual_pass_result) on the first, middle and last third of the
 *              strip's length in the order the UV pass read them: [offset,
 *              rise, 1 = clear enough to line up by]
 *   "first", "at", "ch"  the code, the sample it was reached at, and then per
 *              change the samples since the change before, with a sign when
 *              it differs from the one before it: + one step forward, - one
 *              back, ! two at once
 * About 4 bytes a change: 4 to 5 kB for a long strip. A ruler edge that
 * trembles could make many more, so only the LAST CQ_DD_RLOG_MAX changes are
 * written ("skipped" says how many were left out before them).
 *
 * 4.3.148 (issue 230): A SECOND LINE, "dual_trace", for every strip that was
 * refused (the lamp pass, or the UV pass after it) and for the first accepted
 * one of the session to compare with. It is the event "ruler_strip" of a
 * single scan, field for field, for the LAMP pass: how the light went along
 * the row ("trace"), where the patches were cut ("cut", none when refused),
 * the ruler of that pass ("changes") and what ArgyllCMS's recogniser saw
 * ("recogniser"), and besides
 *   "refused"  "lamp", "uv" or "" (accepted); "why" as in dual_pass_result
 *   "uv_readings", "uv_trace", "uv_trace_step"  the UV pass's own light at
 *              380-400 nm along the row, one number a point, 0..1000 of its
 *              maximum; empty when the UV pass was not lined up (refused before)
 * The app puts it into the diagnostics file and keeps the long lists out of
 * its log. Written by the same thread at the same moment: nothing waits. */
#define CQ_DD_RLOG_MAX 6000
/* ... and "dual_trace" has the lamp pass's first 3000 (a long strip has about 500);
 * the others count as "changes_dropped" there. */
#define CQ_DD_TRACE_MAX 3000

typedef struct {
	char strip[64];			/* escaped */
	char why[40];
	char align[24];
	cq_ruler_rec r;			/* owned */
	int n1, n2;				/* readings of the lamp / UV pass */
	long pause_ms;			/* lamp pass's end to the UV trigger */
	double *lp, *up;		/* owned: the positions (up less *off* when lined up) */
	int nl, nu;				/* readings behind the two signals */
	double *lsig, *usig;	/* owned: what the passes were lined up by */
	double lo, hi, off;
	int lamp_ok, aborted;	/* 4.3.148: the lamp pass was read / the strip was left with a key */
	char reason[128];		/* escaped: why ArgyllCMS refused the lamp pass */
	int firmware;
} cq_dd_rlog;

static cq_dd_rlog *cq_dd_rl = NULL;		/* waits to be written */
static athread *cq_dd_rl_th = NULL;		/* writes one */

static void cq_dd_rlog_free(cq_dd_rlog *g) {
	if (g == NULL)
		return;
	cq_ruler_rec_clear(&g->r);
	free(g->lp);
	free(g->up);
	free(g->lsig);
	free(g->usig);
	free(g);
}

/* 4.3.148: the event "dual_trace" (above). The caller holds the output lock. */
static void cq_dd_rlog_trace(const cq_dd_rlog *g) {
	static int accepted_said = 0;
	const cq_ruler_rec *r = &g->r;
	long lend = r->clocks > 0 ? (long)g->n1 * r->clocks : 0, at = 0;
	int i, n, nch, step = 1;
	double top = 0.0;
	if (g->why[0] == '\0') {
		if (accepted_said)
			return;
		accepted_said = 1;
	} else if (g->lamp_ok && g->aborted)
		return;				/* a Stop before the second pass: nothing was refused */
	if (lend > r->kept)
		lend = r->kept;
	for (nch = 0; nch < r->nch && (at += r->ch_gap[nch]) < lend; nch++)
		;
	n = nch < CQ_DD_TRACE_MAX ? nch : CQ_DD_TRACE_MAX;
	fprintf(stdout, "\n{\"event\":\"dual_trace\",\"strip\":\"%s\",\"reason\":\"%s\","
	        "\"refused\":\"%s\",\"why\":\"%s\",\"align\":\"%s\",\"firmware\":%d,"
	        "\"instrument\":\"i1pro2\",\"result\":\"%s\",\"ended\":\"%s\",\"icom_err\":%d,"
	        "\"samples\":%ld,\"bytes\":%ld,\"readings\":%d,\"clocks\":%d,\"clock_s\":%.9g,"
	        "\"inttime\":%.9g,\"first\":%d,\"changes_dropped\":%ld,\"argyll_used\":false,"
	        "\"giveup\":\"%s\",\"cut_domain\":%d,\"trace_domain\":%d,\"trace_step\":%d,"
	        "\"uv_readings\":%d",
	        g->strip, g->reason, g->why[0] == '\0' ? "" : g->lamp_ok && strcmp(g->why, "lamp") != 0
	        ? "uv" : "lamp", g->why, g->align, g->firmware, g->lamp_ok ? "read" : "misread",
	        cq_ruler_end_name(r->ended), r->icom_err, lend, r->bytes, g->n1, r->clocks,
	        r->clock_s, r->clock_s * r->clocks, r->first, (long)(nch - n),
	        cq_ruler_giveup_name(r->giveup), r->cut_domain, r->trace_domain, r->trace_step, g->n2);
	cq_ruler_rec_print_recogniser(stdout, r);
	fprintf(stdout, ",\"cut\":[");
	for (i = 0; i < r->ncut; i++)
		fprintf(stdout, "%s%d,%d", i ? "," : "", r->cut_ss[i], r->cut_no[i]);
	fprintf(stdout, "],\"changes\":[");
	for (i = 0; i < n; i++)
		fprintf(stdout, "%s%d,%d", i ? "," : "", r->ch_gap[i], r->ch_code[i]);
	fprintf(stdout, "],\"trace\":[");
	for (i = 0; i < r->ntrace * 3 && r->trace != NULL; i++)
		fprintf(stdout, "%s%u", i ? "," : "", (unsigned)r->trace[i]);
	n = g->usig != NULL ? g->nu : 0;
	for (i = 0; i < n; i++)
		if (g->usig[i] > top)
			top = g->usig[i];
	if (!(top > 0.0))
		n = 0;
	if (n > CQ_RULER_MAXTRACE_OUT)
		step = (n + CQ_RULER_MAXTRACE_OUT - 1) / CQ_RULER_MAXTRACE_OUT;
	fprintf(stdout, "],\"uv_trace_step\":%d,\"uv_trace\":[", step);
	for (i = 0; i < n; i += step) {
		double a = 0.0;
		int k;
		for (k = i; k < i + step && k < n; k++)
			a += g->usig[k];
		a = a / (k - i) / top;
		fprintf(stdout, "%s%d", i ? "," : "", a > 0.0 ? (int)(a * 1000.0 + 0.5) : 0);
	}
	fprintf(stdout, "]}\n");
}

static int cq_dd_rlog_write(void *pp) {
	cq_dd_rlog *g = (cq_dd_rlog *)pp;
	static const int order[4] = { 0, 1, 3, 2 };
	const cq_ruler_rec *r = &g->r;
	long lend = -1, u0 = -1, at = 0, at0 = 0, net[3] = { 0, 0, 0 };
	int jumps[3] = { 0, 0, 0 }, changes[3] = { 0, 0, 0 };
	int i, prev = r->first & 3, first = r->first & 3, n = 0, skip, sign = 0;
	double off[3], rise[3];
	int clear[3];

	if (g->n1 > 0 && r->clocks > 0)
		lend = (long)g->n1 * r->clocks;
	if (g->n2 > 0 && r->clocks > 0 && (u0 = r->samples - ((long)g->n2 * r->clocks - 5)) < 0)
		u0 = -1;
	skip = r->nch > CQ_DD_RLOG_MAX ? r->nch - CQ_DD_RLOG_MAX : 0;
	for (i = 0; i < r->nch; i++) {
		int c = r->ch_code[i] & 3, d = (order[c] - order[prev] + 4) % 4, w;
		at += r->ch_gap[i];
		prev = c;
		if (i + 1 == skip) {
			first = c;
			at0 = at;
		}
		w = u0 >= 0 && at >= u0 ? 2 : lend >= 0 && at < lend ? 0 : 1;
		changes[w]++;
		if (d == 2)
			jumps[w]++;
		else
			net[w] += d == 1 ? 1 : d == 3 ? -1 : 0;
	}
	if (g->lsig != NULL && g->usig != NULL && g->lp != NULL && g->up != NULL && g->hi > g->lo) {
		double t = (g->hi - g->lo) / 3.0;
		int back = g->up[g->nu - 1] < g->up[0];
		for (i = 0; i < g->nu; i++)
			g->up[i] += g->off;			/* as read, before it was lined up */
		for (n = 0; n < 3; n++) {
			int k = back ? 2 - n : n;
			const char *w = cq_dual_align(g->nl, g->lp, g->lsig, g->nu, g->up, g->usig,
			                              g->lo + k * t, g->lo + (k + 1) * t, &off[n], &rise[n]);
			clear[n] = w == NULL || strcmp(w, CQ_DUAL_NOT_LINED_UP) != 0;
			if (!(rise[n] < 1e6))
				rise[n] = -1.0;
		}
	}
	cq_out_lock();
	fprintf(stdout, "\n{\"event\":\"dual_ruler\",\"strip\":\"%s\",\"why\":\"%s\",\"align\":\"%s\","
	        "\"ended\":%d,\"giveup\":%d,\"icom_err\":%d,\"usb_errs\":%d,"
	        "\"samples\":%ld,\"kept\":%ld,\"ms\":%d,\"pause_ms\":%ld,\"clocks\":%d,\"clock_us\":%.4g,"
	        "\"lamp\":[%ld,%ld],\"uv\":[%ld,%ld],\"net\":[%ld,%ld,%ld],\"jumps\":[%d,%d,%d],"
	        "\"changes\":[%d,%d,%d],\"dropped\":%ld,\"thirds\":[",
	        g->strip, g->why, g->align, r->ended, r->giveup, r->icom_err, r->usb_errs,
	        r->samples, r->kept, r->rate_ms, g->pause_ms, r->clocks, r->clock_s * 1e6,
	        lend >= 0 ? 0L : -1L, lend, u0, u0 >= 0 ? r->samples : -1L,
	        net[0], net[1], net[2], jumps[0], jumps[1], jumps[2],
	        changes[0], changes[1], changes[2], r->ch_dropped);
	for (i = 0; i < n; i++)
		fprintf(stdout, "%s[%.2f,%.3g,%d]", i ? "," : "", off[i], rise[i], clear[i]);
	fprintf(stdout, "],\"skipped\":%d,\"first\":%d,\"at\":%ld,\"ch\":\"", skip, first, at0);
	prev = first;
	for (i = skip; i < r->nch; i++) {
		int c = r->ch_code[i] & 3, d = (order[c] - order[prev] + 4) % 4;
		int s = d == 1 ? '+' : d == 3 ? '-' : '!';
		fprintf(stdout, "%c%d", s != sign ? s : ' ', r->ch_gap[i]);
		sign = s;
		prev = c;
	}
	fprintf(stdout, "\"}\n");
	cq_dd_rlog_trace(g);		/* 4.3.148 */
	fflush(stdout);
	cq_out_unlock();
	cq_dd_rlog_free(g);
	return 0;
}

static void cq_dd_rlog_join(void) {
	if (cq_dd_rl_th == NULL)
		return;
	cq_dd_rl_th->wait(cq_dd_rl_th);
	cq_dd_rl_th->del(cq_dd_rl_th);
	cq_dd_rl_th = NULL;
}

/* The strip's own events are out and the helper waits: write what waits. */
static void cq_dd_rlog_flush(void) {
	cq_dd_rlog *g = cq_dd_rl;
	if (g == NULL)
		return;
	cq_dd_rl = NULL;
	cq_dd_rlog_join();			/* the strip before: long done */
	if ((cq_dd_rl_th = new_athread(cq_dd_rlog_write, (void *)g)) == NULL)
		cq_dd_rlog_write((void *)g);
}

/* The end of the process: the last strip's line, whole. */
static void cq_dd_rlog_atexit(void) {
	cq_dd_rlog *g = cq_dd_rl;
	if (cq_exiting_on_signal)
		return;
	cq_dd_rlog_join();
	cq_dd_rl = NULL;
	if (g != NULL)
		cq_dd_rlog_write((void *)g);
}

/* The strip is decided: *r and the positions move into the waiting line. */
static void cq_dd_rlog_keep(cq_dd_rlog *g, const char *strip_esc, const char *why,
                            const char *align, cq_ruler_rec *r, int n1, int n2, double **lp,
                            double **up, long pause_ms) {
	static int registered = 0;
	snprintf(g->strip, sizeof(g->strip), "%s", strip_esc);
	snprintf(g->why, sizeof(g->why), "%s", why != NULL ? why : "");
	snprintf(g->align, sizeof(g->align), "%s", align != NULL ? align : "");
	g->r = *r;
	memset(r, 0, sizeof(*r));
	g->n1 = n1;
	g->n2 = n2;
	g->pause_ms = pause_ms;
	g->lp = *lp;
	g->up = *up;
	*lp = *up = NULL;
	if (!registered) {
		registered = 1;
		atexit(cq_dd_rlog_atexit);
	}
	cq_dd_rlog_free(cq_dd_rl);		/* never two: each prompt writes the one before */
	cq_dd_rl = g;
}

/* SECOND FIX ROUND (2026-11-21): the UV pass lined up with the lamp pass.
 * The driver kept the lamp pass's own 380-400 nm readings; weighted by the
 * tile's T / W there they are what the UV pass must read at the same place
 * (nothing glows below 410 nm). cq_dual_align finds the offset, the UV
 * positions are corrected by it. Without those readings (cannot happen on
 * the instrument path, only if memory ran out) the strip is cut uncorrected,
 * as before the fix round, and the log says so (state "not_measured"). With
 * nothing clear to line up by (CQ_DUAL_NOT_LINED_UP) it is cut uncorrected
 * with 4.3.54's central window (state "not_lined_up"). */
static const char *cq_dd_align(int npatch, const int (*cells)[2], int n1, const double *lp,
                               int nuv, double *up, const double *U,
                               double *off, double *rise, const char **state,
                               cq_dd_rlog *rl) {
	double *ls = NULL, *lsig = NULL, *usig = NULL, lo = 0.0, hi = 0.0;
	int nls = 0, nl, i, k;
	const char *why = NULL;
	*state = "not_measured";
	if (!i1pro2_cq_dual_take_lamp_readings(cq_dd.it, &ls, &nls) || nls <= 1)
		return NULL;
	nl = nls < n1 ? nls : n1;
	lsig = (double *)malloc(sizeof(double) * (size_t)(nl > 0 ? nl : 1));
	usig = (double *)malloc(sizeof(double) * (size_t)(nuv > 0 ? nuv : 1));
	if (lsig == NULL || usig == NULL) {
		free(ls); free(lsig); free(usig);
		return NULL;
	}
	for (i = 0; i < nl; i++) {
		double a = 0.0;
		for (k = 0; k < CQ_DUAL_LS_BANDS; k++)
			a += ls[i * CQ_DUAL_LS_BANDS + k] * cq_dd.cal.T[k] / cq_dd.cal.W[k];
		lsig[i] = a / (double)CQ_DUAL_LS_BANDS;
	}
	for (i = 0; i < nuv; i++) {
		double a = 0.0;
		for (k = 0; k < CQ_DUAL_LS_BANDS; k++)
			a += U[i * CQ_DUAL_NB + k];
		usig[i] = a / (double)CQ_DUAL_LS_BANDS;
	}
	for (k = 0; k < npatch; k++) {
		int s = cells[k][0], n = cells[k][1];
		double a, b;
		if (n < 1 || s < 0 || s + n > n1)
			continue;
		a = lp[s];
		b = lp[s + n - 1];
		if (k == 0 || (a < b ? a : b) < lo) lo = a < b ? a : b;
		if (k == 0 || (a < b ? b : a) > hi) hi = a < b ? b : a;
	}
	why = cq_dual_align(nl, lp, lsig, nuv, up, usig, lo, hi, off, rise);
	if (why != NULL && strcmp(why, CQ_DUAL_NOT_LINED_UP) == 0) {
		*state = "not_lined_up";	/* cut uncorrected with 4.3.54's window (header) */
		why = NULL;
		*off = 0.0;
	} else {
		*state = why == NULL ? "lined_up" : "refused";
		if (why == NULL)
			for (i = 0; i < nuv; i++)
				up[i] -= *off;
	}
	free(ls);
	if (rl != NULL) {			/* 4.3.134: handed on to the log's line */
		rl->nl = nl;
		rl->nu = nuv;
		rl->lsig = lsig;
		rl->usig = usig;
		rl->lo = lo;
		rl->hi = hi;
		rl->off = strcmp(*state, "lined_up") == 0 ? *off : 0.0;
	} else {
		free(lsig);
		free(usig);
	}
	return why;
}

/* 4.3.134: a UV pass refused by its offset alone (CQ_DUAL_MAX_OFFSET): how many
 * readings each patch would have had without the offset, so the app says "your
 * speed was fine" only when it was. Numbers for the text and the log; the pass
 * stays refused. The caller frees it; NULL: not known. */
static int *cq_dd_aligned_counts(int npatch, const int (*cells)[2], int n1, const double *lp,
                                 int nuv, const double *up, const double *U, double off) {
	double *x = (double *)malloc(sizeof(double) * (size_t)(nuv > 0 ? nuv : 1));
	double *cut = (double *)malloc(sizeof(double) * CQ_DUAL_NB * (size_t)npatch);
	int *c = (int *)calloc((size_t)npatch, sizeof(int)), i;
	if (x != NULL && cut != NULL && c != NULL) {
		for (i = 0; i < nuv; i++)
			x[i] = up[i] - off;
		(void)cq_dual_cut(CQ_DUAL_NB, npatch, cells, n1, lp, nuv, x, U, CQ_DUAL_TRIM,
		                  CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, cut, c);
	} else {
		free(c);
		c = NULL;
	}
	free(x);
	free(cut);
	return c;
}

/* 2026-12-31: was the press after a first pass the app doubts ONE PRESS IN PLACE,
 * not a second pass? Yes when its readings cannot be placed on the ruler, or when
 * they cover less than half of the lamp pass's way: such a pass never gives M1 / M2
 * for every patch, so nothing that could be kept is lost. */
static int cq_dd_press_in_place(inst *it, const cq_ruler_rec *r, int got_r, int nuv) {
	double *lp = NULL, *up = NULL;
	int n1 = i1pro2_cq_dual_lamp_count(it), in_place = 1;
	if (got_r && r->valid && r->clocks > 0 && n1 > 1 && nuv > 1
	 && cq_dd_positions(r, n1, nuv, &lp, &up))
		in_place = fabs(up[nuv - 1] - up[0]) < 0.5 * fabs(lp[n1 - 1] - lp[0]);
	free(lp);
	free(up);
	return in_place;
}

/* 4.3.149: what the app needs to say why a lamp pass was refused, or that a patch was
 * skipped in an accepted one, BEFORE the press or the second pass: the event
 * "dual_pass_one_ruler", right before "dual_pass", with the fields of "ruler_strip"
 * that describe the pass (workflow/strip_reasons.py works on both alike). The light
 * ("trace") only for a refused pass. A copy: the strip goes on as before, and no line
 * comes when the ruler has nothing to say. */
static void cq_dd_say_lamp_ruler(inst *it, const char *sb, int lamp_ok, inst_code lamp_rv) {
	cq_ruler_rec r;
	char why[128];
	int i;
	if (!i1pro2_cq_dual_look(it, &r))
		return;
	why[0] = '\0';
	if (!lamp_ok)
		cq_json_escape(why, sizeof(why), it->interp_error(it, lamp_rv));
	if (r.nch > 0 && r.nch <= CQ_DD_TRACE_MAX && (lamp_ok ? r.ncut > 0 : r.ntrace > 0)) {
		cq_out_lock();
		fprintf(stdout, "\n{\"event\":\"dual_pass_one_ruler\",\"strip\":\"%s\",\"reason\":\"%s\","
		        "\"instrument\":\"i1pro2\",\"result\":\"%s\",\"ended\":\"%s\",\"readings\":%d,"
		        "\"clocks\":%d,\"clock_s\":%.9g,\"first\":%d,\"cut_domain\":%d,\"trace_domain\":%d,"
		        "\"trace_step\":%d", sb, why, lamp_ok ? "read" : "misread",
		        cq_ruler_end_name(r.ended), r.readings, r.clocks, r.clock_s, r.first,
		        r.cut_domain, r.trace_domain, r.trace_step);
		cq_ruler_rec_print_recogniser(stdout, &r);
		fprintf(stdout, ",\"cut\":[");
		for (i = 0; i < r.ncut; i++)
			fprintf(stdout, "%s%d,%d", i ? "," : "", r.cut_ss[i], r.cut_no[i]);
		fprintf(stdout, "],\"changes\":[");
		for (i = 0; i < r.nch; i++)
			fprintf(stdout, "%s%d,%d", i ? "," : "", r.ch_gap[i], r.ch_code[i]);
		fprintf(stdout, "],\"trace\":[");
		for (i = 0; !lamp_ok && i < r.ntrace * 3; i++)
			fprintf(stdout, "%s%u", i ? "," : "", (unsigned)r.trace[i]);
		fprintf(stdout, "]}\n");
		fflush(stdout);
		cq_out_unlock();
	}
	cq_ruler_rec_clear(&r);
}

/* (c) a hand strip, right after the lamp pass's read_strip. */
static void cq_dd_strip(inst *it, const char *strip, inst_code *rv, int npatch, int sguide,
                        double pwid, double gwid, double twid) {
	cq_dual_lamp l;
	cq_dual_uv u;
	cq_ruler_rec r;
	ipatch *v2 = NULL;
	double *lp = NULL, *up = NULL, *cutv = NULL;
	int *counts = NULL;
	int *aligned = NULL;	/* 4.3.134: a pass refused by its offset alone, counted in place */
	inst_code rv2;
	int lamp_ok, got_r = 0, calibrate = 0, left_open = 0;
	double flat_c = -1.0, flat_w = -1.0;	/* -1: not measured / not judged */
	double harm1 = -1.0, harm2 = -1.0;	/* 4.3.118: the window's harm (-1 not judged) */
	int harm_judged = -1;		/* patches the harm judged (-1 not asked) */
	const char *harm_by = "";	/* "harm", "flatness" (too few judged) or "" */
	char *wjs = NULL;	/* 4.3.118: the per-patch UV windows for the log (cq_dd_windows_json) */
	cq_dd_rlog *rl = NULL;	/* 4.3.134: the ruler record for the log */
	inst_code lamp_rv;		/* 4.3.148: what the lamp pass's read said, for the same */
	double align_off = 0.0, align_rise = -1.0;	/* the UV pass's measured offset */
	const char *align_state = "not_reached";
	const char *why = NULL, *pairing = "";
	char sb[64];

	int red_net = 0;	/* 4.3.130: the red's safety net ends the session (cq_red_over) */
	cq_red_new_strip();
	cq_dd.n = 0;
	cq_dd.why = "record";
	memset(&u, 0, sizeof(u));
	memset(&r, 0, sizeof(r));
	if (!cq_dd.on)
		return;
	lamp_ok = *rv == inst_ok;
	lamp_rv = *rv;
	if (!i1pro2_cq_dual_take_lamp(it, &l))
		memset(&l, 0, sizeof(l));
	/* an aborted or commanded lamp pass ends here (nothing to close: a
	 * lamp pass that never triggered started no ruler stream) */
	if ((*rv & inst_mask) == inst_user_abort) {
		cq_dd.uncal = NULL;
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
		free(l.L);
		return;
	}
	cq_json_escape(sb, sizeof(sb), strip);
	/* 4.3.49: the last calibration cannot give M1 / M2, so the strip loop
	 * read this strip as a plain lamp scan (no ruler stream: no second pass
	 * is due). The first such strip after that calibration is refused with
	 * "calibrate again" (a misread: read again); read again without a new
	 * calibration, it is kept as M0 and M1 / M2 end, as before.
	 * 4.3.115 (issue 226): refused ONLY for a reason a new calibration can
	 * mend (cq_dd_cal_reason, the spot path's rule since 4.3.49; design
	 * section 11). For any other (the factory tables, bad_uv_tables or
	 * no_uv_tables; bad_values) the strip is kept as M0 at once and M1 / M2
	 * end: a new calibration cannot change the tables, and a tester was asked
	 * to calibrate again for nothing. */
	if (cq_dd.uncal != NULL) {
		const char *cw = cq_dd.uncal;
		int again;
		cq_dd.uncal = NULL;
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
		free(l.L);
		if (*rv != inst_ok)
			return;			/* ArgyllCMS's own misread: read again, as always */
		again = cq_dd_cal_reason(cw) && cq_dd_ask_calibration();
		cq_dd_result("strip", strip, cw, 0, NULL, 0, NULL, "", again, NULL);
		cq_dd.why = cw;
		cq_dd.n = 0;
		if (again)
			*rv = inst_misread;	/* calibrate again, then the strip again */
		return;
	}
	/* pass 2 of 2 only as a RECORDED form (safety review 2026-11-18, M2): the
	 * lamp pass counted readings in a ruler stream that still runs, so the UV
	 * trigger carries "ruler end" (0x0209) and closes it. Otherwise (the lamp
	 * pass's trigger or read failed, the ruler was given up, or a UV pass was
	 * left with Esc and this lamp pass could not start a stream) no UV pass
	 * can be lined up with this or any later lamp pass: M1 / M2 end for the
	 * session, M0 goes on; a stream left running is drained until the close,
	 * as the ruler check does. The driver refuses such a UV trigger too. */
	if (!i1pro2_cq_dual_uv_pass_ready(it)) {
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
		free(l.L);
		cq_dd_result("strip", strip, "dual_needs_ruler", 0, NULL, 0, NULL, "", 0, NULL);
		cq_dd.why = "dual_needs_ruler";
		cq_dd.on = 0;
		cq_cond_lose("dual_dual_needs_ruler");
		return;
	}
	/* the helper asks for it itself. After a lamp pass ArgyllCMS did not
	 * recognise (lamp_ok false) the same recorded UV trigger is still the only
	 * form that closes the ruler stream, so the helper waits for it as before;
	 * since 4.3.58 (item 17, approved as a direction by Basti, 23 Nov 2026)
	 * the app asks for ONE press in place there, not a second pass, answers
	 * the misread that follows with Retry itself, and asks for pass 1 again.
	 * Nothing changes on the wire; only the blue is not sent then. */
	cq_dd_say_lamp_ruler(it, sb, lamp_ok, lamp_rv);	/* 4.3.149: before the app is asked for anything */
	cq_dd_first_wrong = 0;		/* the app may say so once it has this event */
	cq_emit_raw("{\"event\":\"dual_pass\",\"strip\":\"%s\",\"pass\":\"uv\",\"of\":2,"
	            "\"lamp_ok\":%s%s}", sb, lamp_ok ? "true" : "false",
	            cq_red_wanted(lamp_ok) ? ",\"red_at_once\":true" : "");	/* 4.3.130: the app's text */
	/* 4.3.52: the blue "second pass due" (lights Beta, result signals, an
	 * i1Pro 2): due a moment after pass 1, sent from the wait below */
	cq_lights_second_pass_due(lamp_ok);
	/* 4.3.49: a calibration asked for during this wait runs at the next
	 * strip prompt (never over the open ruler stream), and a command that
	 * would leave the wait (a jump, a move) is held: the wait goes on */
	cq_cal_gate_set(0);
	cq_dd_end_key = 0;
	cq_dd_end_by = 0.0;
	if ((v2 = (ipatch *)calloc((size_t)npatch, sizeof(ipatch))) == NULL)
		rv2 = inst_internal_error;
	else for (;;) {
		int held, ek;
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_UV);
		rv2 = it->read_strip(it, "STRIP", npatch, (char *)strip, sguide, pwid, gwid, twid, v2);
		if ((rv2 & inst_mask) != inst_user_abort)
			break;			/* the press (its trigger closed the stream), or an error */
		if ((held = cq_dd_held_command()) != 0) {
			i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
			cq_emit_raw("{\"event\":\"dual_pass_held\",\"strip\":\"%s\",\"cmd\":\"%s\"}", sb,
			            held == 'g' || held == 'G' ? "goto" : held == 'm' ? "file_as"
			            : held == 'u' ? "turn" : held == 'n' || held == 'N' ? "next_unread"
			            : held == 'b' || held == 'B' ? "back" : "forward");
			continue;
		}
		/* 4.3.72 (helper 2026-11-29a): a Stop, an End measurement or any other
		 * key that would leave the wait. Leaving it now would leave the ruler
		 * stream open, and a tester's i1Pro 2 then answered nothing more
		 * until it was unplugged (USB time-outs, "Read less bytes for
		 * measurement read than expected"; twice in one morning, only when
		 * the Stop came before the press). So the key is KEPT, the person is
		 * asked for the press (event dual_press_to_end), and the wait goes on
		 * exactly as for a held move: nothing is sent while it waits. After
		 * the press the key is acted on (below). If no press comes within
		 * CQ_DD_END_PRESS_MS the wait is left with the key anyway
		 * (cq_uicallback) and the app is told the stream is still open
		 * (dual_end_without_press: unplug and plug in again). */
		if (cq_dd_end_key != 0 && cq_dd_end_by > 0.0 && cq_now_ms() > cq_dd_end_by) {
			(void)cq_dd_end_take();		/* the kept key, which cq_uicallback put there */
			break;
		}
		if ((ek = cq_dd_end_take()) == 0)
			break;			/* left some other way: as before */
		i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);
		if (cq_dd_end_key != 0)
			cq_dd_end_key = ek;		/* a later choice replaces it; the bound stays */
		else {
			int ms = cq_dd_end_press_ms();
			cq_dd_end_key = ek;
			cq_dd_end_by = cq_now_ms() + (double)ms;
			cq_emit_raw("{\"event\":\"dual_press_to_end\",\"strip\":\"%s\",\"cmd\":\"%s\","
			            "\"lamp_ok\":%s,\"within_s\":%d}", sb,
			            ek == 'd' || ek == 'D' ? "done" : ek == 'h' ? "hold"
			            : (ek == 0x1b || ek == 0x03 || ek == 'q' || ek == 'Q') ? "quit" : "other",
			            lamp_ok ? "true" : "false", ms / 1000);
		}
	}
	i1pro2_cq_dual_arm(it, CQ_DUAL_PHASE_OFF);	/* the UV switch off on every way out */
	cq_lights_second_pass_over();	/* 4.3.52: a blue not sent by now is skipped */
	free(v2);
	(void)i1pro2_cq_dual_take_uv(it, &u);
	got_r = i1pro2_cq_ruler_take(it, &r);
	if (got_r && r.valid)	/* no memory: no line, nothing else */
		rl = (cq_dd_rlog *)calloc(1, sizeof(cq_dd_rlog));
	/* 4.3.72: the bound ran out without the press: the ruler stream is still
	 * open (nothing closes it but that press); said after the strip's result */
	left_open = cq_dd_end_key != 0 && (rv2 & inst_mask) == inst_user_abort;
	/* 4.3.130, only when the opt-in red was sent or tried in this strip: its
	 * safety net (cq_red_over, by the lights) */
	if ((red_net = cq_red_over(it, sb, got_r ? r.ended : -1, rv2, left_open)) != 0) {
		left_open = 1;
		cq_dd_end_key = 0x1b;
	}
	if (left_open) {
		/* safety review, open point 6: whatever was kept (End measurement, a
		 * hold), the session ends now: Esc, and the strip loop ends without
		 * its prompt (cq_dd_must_end) */
		cq_dd_end_key = 0x1b;
		cq_dd_must_end = 1;
	}

	/* 4.3.72: a Stop or any other key that left the wait comes FIRST, also
	 * after a refused first pass (before, "lamp" was checked first there and
	 * the Stop was dropped: the strip became a misread, the app sent Retry
	 * and the next lamp pass went out over the open stream). A kept key
	 * (cq_dd_end_key) is acted on now that the press has closed the stream:
	 * this strip is not filed, as for a Stop at the wait before. */
	/* 4.3.118 (issue 226): a UV pass whose read FAILED. Its own error was
	 * replaced by the strip's misread below ("No device error"), so the log
	 * never said what failed: Rouli16's i1Pro 2 ended four UV passes 32.4 s
	 * after the press (the scan read's timeout, i1pro_imp.c readmeasurement:
	 * 2 s + 30 s of readings) with no UV-LED trigger counted, and the ruler
	 * was then given up for the session. Said once, numbers only. */
	if (rv2 != inst_ok && (rv2 & inst_mask) != inst_user_abort) {
		cq_dual_times tt;
		memset(&tt, 0, sizeof(tt));
		i1pro2_cq_dual_times(it, &tt);
		cq_emit_raw("{\"event\":\"dual_uv_read_failed\",\"strip\":\"%s\",\"rv\":\"0x%x\","
		            "\"uv_triggers\":%d,\"ruler_record\":%s,\"ruler_ended\":%d,"
		            "\"ruler_giveup\":%d,\"ruler_icom_err\":%d,\"ruler_bytes\":%ld,"
		            "\"uv_dark_ms\":%ld,\"uv_trigger_ms\":%ld,\"uv_done_ms\":%ld}",
		            sb, (unsigned int)rv2, u.uv_triggers, got_r ? "true" : "false",
		            got_r ? r.ended : -1, got_r ? r.giveup : -1, got_r ? r.icom_err : -1,
		            got_r ? r.bytes : -1L, cq_dd_after(tt.uv_dark, tt.lamp_done),
		            cq_dd_after(tt.uv_trigger, tt.lamp_done), cq_dd_after(tt.uv_done, tt.lamp_done));
	}
	if (cq_dd_end_key != 0 || (rv2 & inst_mask) == inst_user_abort) {
		*rv = inst_user_abort;	/* the loop handles the key or command */
		why = lamp_ok ? "uv_pass_missing" : "lamp";
	} else if (!lamp_ok)
		why = "lamp";
	else if (u.nread > CQ_DUAL_MAX_UV_READINGS)
		why = "uv_pass_too_long";	/* refused whole (S3): move a little faster */
	else if (rv2 != inst_ok || u.n <= 0)
		why = "uv_pass_missing";
	else if ((why = cq_dd_fits(1, u.clocks)) != NULL)
		calibrate = cq_dd_cal_reason(why) && cq_dd_ask_calibration();
	else if (l.n != npatch || l.L == NULL)
		why = "record";
	else if (!got_r || !r.valid || r.ended != CQ_RULER_END_SHORT || r.ncut != npatch
	      || r.clocks <= 0)
		why = "dual_needs_ruler";
	if (why == NULL) {
		int n1, k;
		/* the lamp pass's readings (the driver kept the count at the lamp
		 * pass's end); the UV pass's are the stream's last ones */
		n1 = i1pro2_cq_dual_lamp_count(it);
		if (n1 <= 0 || !cq_dd_positions(&r, n1, u.n, &lp, &up))
			why = "no_ruler";
		else if ((cutv = (double *)malloc(sizeof(double) * CQ_DUAL_NB * (size_t)npatch)) == NULL
		      || (counts = (int *)malloc(sizeof(int) * (size_t)npatch)) == NULL)
			why = "memory";
		else {
			int (*cells)[2] = (int (*)[2])malloc(sizeof(int) * 2 * (size_t)npatch);
			if (cells == NULL)
				why = "memory";
			else {
				for (k = 0; k < npatch; k++) {
					cells[k][0] = r.cut_ss[k];
					cells[k][1] = r.cut_no[k];
				}
				/* second fix round of 2026-11-21: line the UV pass up with the lamp
				 * pass by their 380-400 nm readings (cq_dual_align), then cut */
				why = cq_dd_align(npatch, (const int (*)[2])cells, n1, lp, u.n, up, u.U,
				                  &align_off, &align_rise, &align_state, rl);
				if (why == NULL)
				why = cq_dual_cut(CQ_DUAL_NB, npatch, (const int (*)[2])cells, n1, lp,
				                  u.n, up, u.U, CQ_DUAL_TRIM, CQ_DUAL_MIN_UV,
				                  cq_dd_edge(align_state), cutv, counts);
				/* 4.3.118 (issue 226, Basti 2026-12-20): a lined-up pass is judged
				 * by its harm, M1 / M2 from the averaged readings against the inner
				 * window's (chromiq_dualscan.h, CQ_DUAL_MAX_WINDOW_HARM) */
				/* fix round of 2026-11-21: both alignment measures for the log */
				flat_c = cq_dual_flatness(CQ_DUAL_NB, npatch, (const int (*)[2])cells, lp,
				                          u.n, up, u.U, CQ_DUAL_TRIM);
				flat_w = cq_dd_edge(align_state) >= 0.0
				         ? cq_dual_window_flatness(CQ_DUAL_NB, npatch, (const int (*)[2])cells,
				                                   lp, u.n, up, u.U, CQ_DUAL_EDGE_STEPS) : -1.0;
				if (why == NULL && cq_dd_edge(align_state) >= 0.0) {
					double *inner = (double *)malloc(sizeof(double) * CQ_DUAL_NB * (size_t)npatch);
					int *icnt = (int *)malloc(sizeof(int) * (size_t)npatch);
					if (inner == NULL || icnt == NULL)
						why = "memory";
					else {
						double h;
						cq_dual_inner(CQ_DUAL_NB, npatch, (const int (*)[2])cells, n1, lp, u.n, up,
						              u.U, CQ_DUAL_TRIM, inner, icnt);
						h = cq_dual_window_harm(&cq_dd.cal, cq_dual_scale, npatch, l.L, cutv,
						                        inner, icnt, &harm1, &harm2, &harm_judged);
						/* fewer than half judged: the window flatness decides
						 * (the stricter side, review 2026-12-20) */
						why = cq_dual_window_verdict(h, harm_judged, npatch,
						                             flat_w >= 0.0 ? flat_w : (double)NAN,
						                             &harm_by);
					}
					free(inner);
					free(icnt);
				}
				wjs = cq_dd_windows_json(npatch, (const int (*)[2])cells, n1, lp, u.n, up, u.U,
				                         cq_dd_edge(align_state));
				if (strcmp(align_state, "refused") == 0 && why != NULL
				 && strcmp(why, "uv_pass_shifted") == 0)
					aligned = cq_dd_aligned_counts(npatch, (const int (*)[2])cells, n1, lp,
					                               u.n, up, u.U, align_off);
				free(cells);
				if (strcmp(align_state, "refused") == 0) {
					free(counts);		/* no cut was made: no counts to report */
					counts = NULL;
				}
			}
		}
		/* the UV pass belongs to THIS strip (safety review 2026-11-18, M1):
		 * a pass over the neighbouring row, or set down one patch further,
		 * passes every ruler gate; only its LED light at 380-400 nm, which
		 * must follow (T / W) x this lamp pass, tells it apart */
		if (why == NULL) {
			cq_dual_pairing_ev pe;
			why = cq_dual_pairing(&cq_dd.cal, npatch, l.L, cutv, &pe);
			if (why == NULL) {
				pairing = pe.checked ? "checked" : "pairing_not_checked";
				why = cq_dual_not_lined_up(align_state, pe.checked);	/* 2026-12-28 */
			}
		}
		if (why == NULL)
			why = cq_dd_compute(l.L, cutv, npatch, l.clamp);
	}
	/* 2026-12-31: the app said that pass 1 looks wrong and asked for one press in
	 * place. That press ends the strip as after a refused first pass ("lamp": a
	 * misread, the app sends Retry), whatever the few readings of it would be
	 * called. A second pass read all the same (the person keeps the strip) is judged
	 * as always, and so is a read that failed.
	 * M1 / M2 go on after it as long as the driver could read the press. A pass
	 * shorter than the driver can take (12 readings and fewer on the fake USB layer)
	 * makes it give the ruler up, and M1 / M2 then end at the next strip; the same
	 * after a refused first pass. In every tester's log a real i1Pro 2 delivers its
	 * readings in blocks of 20, and the shortest press came as one block. */
	if (cq_dd_first_wrong && lamp_ok && why != NULL && *rv == inst_ok
	 && (rv2 == inst_ok || (rv2 & inst_mask) == inst_misread)
	 && cq_dd_press_in_place(it, &r, got_r, u.n)) {
		cq_emit_raw("{\"event\":\"dual_pass_one_closed\",\"strip\":\"%s\",\"was\":\"%s\"}", sb, why);
		why = "lamp";
		/* nobody was asked to calibrate for this press: the next reading a new
		 * calibration could mend is still refused once with "calibrate again" */
		if (calibrate)
			cq_dd.cal_asked = 0;
		calibrate = 0;
	}
	{	/* after 4.3.54: the pace (readings, times, travel, per patch) */
		cq_dd_pace pc;
		memset(&pc, 0, sizeof(pc));
		pc.n1 = i1pro2_cq_dual_lamp_count(it);
		pc.n2 = u.n;
		pc.clocks = u.clocks > 0 ? u.clocks : r.clocks;
		i1pro2_cq_dual_times(it, &pc.t);
		if (lp != NULL && up != NULL && pc.n1 > 1 && pc.n2 > 1) {
			pc.have = 1;
			pc.lamp_travel = fabs(lp[pc.n1 - 1] - lp[0]);
			pc.uv_travel = fabs(up[pc.n2 - 1] - up[0]);
			pc.lamp_dir = cq_dd_dir(lp, pc.n1);
			pc.uv_dir = cq_dd_dir(up, pc.n2);
			pc.flat_c = flat_c;
			pc.flat_w = flat_w;
			pc.harm1 = harm1;
			pc.harm2 = harm2;
			pc.harm_judged = harm_judged;
			pc.harm_by = harm_by;
			pc.npatch_all = npatch;
			pc.align_off = align_off;
			pc.align_rise = align_rise;
			pc.align_state = align_state;
			pc.aligned = aligned;
			if (counts != NULL && got_r && r.ncut == npatch) {
				pc.cells = r.cut_no;
				pc.counts = counts;
				pc.npatch = npatch;
			}
		}
		cq_dd_result("strip", strip, why, u.n, why == NULL || counts != NULL ? counts : NULL,
		             counts != NULL ? npatch : 0, &u, pairing, calibrate, &pc);
		if (rl != NULL) {	/* 4.3.134: written later (cq_dd_rlog_flush) */
			rl->lamp_ok = lamp_ok;
			rl->aborted = (*rv & inst_mask) == inst_user_abort;
			rl->firmware = i1pro2_cq_ruler_firmware(it);
			if (!lamp_ok && it->interp_error != NULL)
				cq_json_escape(rl->reason, sizeof(rl->reason), it->interp_error(it, lamp_rv));
			cq_dd_rlog_keep(rl, sb, why, align_state, &r, pc.n1, pc.n2, &lp, &up,
			                cq_dd_after(pc.t.uv_trigger, pc.t.lamp_done));
		}
	}
	free(l.L);
	free(u.U);
	free(lp);
	free(up);
	free(cutv);
	free(counts);
	free(aligned);
	cq_ruler_rec_clear(&r);
	if (wjs != NULL) {
		cq_emit_raw("{\"event\":\"dual_pass_windows\",\"strip\":\"%s\",\"why\":\"%s\","
		            "\"align\":\"%s\",\"offset_steps\":%.2f,%s}", sb, why != NULL ? why : "",
		            align_state != NULL ? align_state : "", align_off, wjs);
		free(wjs);
	}
	if (red_net == -1 || red_net == 1)
		cq_emit_raw("{\"event\":\"dual_red_replug\",\"strip\":\"%s\",\"what\":\"%s\"}", sb,
		            red_net < 0 ? "write" : "read");
	else if (left_open)
		cq_emit_raw("{\"event\":\"dual_end_without_press\",\"strip\":\"%s\"}", sb);
	if (cq_dd_end_key != 0) {
		cq_dd_end_give_back(cq_dd_end_key);	/* the strip loop acts on it */
		cq_dd_end_key = 0;
		cq_dd_end_by = 0.0;
	}
	cq_dd.why = why;
	if (why != NULL) {
		cq_dd.n = 0;
		if (*rv == inst_ok && (calibrate || cq_dd_pass_level(why))) {
			*rv = inst_misread;	/* both passes again (after a new calibration) */
			cq_dd.can_keep = strcmp(why, "uv_pass_not_lined_up") == 0;
		}
	}
}
