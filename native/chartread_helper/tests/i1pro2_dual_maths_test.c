/* The i1Pro 2 dual scan's arithmetic in C (chromiq_dualscan.c), on the SAME
 * invented instrument as tests/test_i1pro2_dual_scan_model.py. Prints every
 * number with %.17g; tests/test_i1pro2_dual_scan_engine.py computes the same
 * with workflow/dual_scan in Python and compares. No instrument, no USB.
 * AGPL-3.0 - see ../../instlib/License.txt. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "chromiq_dualscan.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static void invented(cq_dual_cal *c) {
	int j;
	memset(c, 0, sizeof(*c));
	c->nb = CQ_DUAL_NB;
	c->wl_short = 380.0;
	c->wl_long = 730.0;
	c->have_uv_tile = 1;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		double wl = 380.0 + 10.0 * j, x = (wl - 410.0) / 140.0;
		int band = wl >= 410.0 && wl <= 550.0;
		c->kA[j] = band ? 1.2e-4 * (1.0 + 0.8 * sin(M_PI * x)) : 0.0;
		c->kD[j] = band ? c->kA[j] * (1.6 + 0.9 * x) : 0.0;
		c->W[j] = 0.9 + 0.02 * cos(wl / 50.0);
		c->T[j] = 0.012 * exp(-(wl - 380.0) / 25.0) + 1e-4;
		c->E[j] = 2.4e4 * (1.0 + 0.3 * (wl - 380.0) / 350.0);
	}
}

static void patch(int p, double *L, double *U) {
	int j;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		double wl = 380.0 + 10.0 * j;
		L[j] = 0.1 + 0.15 * p + 0.001 * j;
		U[j] = 0.0005 * (p + 1) * exp(-0.5 * pow((wl - 440.0) / 25.0, 2.0))
		     + 0.012 * exp(-(wl - 380.0) / 25.0) * L[j];
	}
}

/* The pairing check (safety review 2026-11-18, M1) on cases from a file named
 * by CQ_DUAL_PAIRING_CASES (tests/test_i1pro2_dual_scan_pairing_c.py writes
 * it): per case "case <name> <n>", then lines "W", "T", "E" and n lines "L",
 * n lines "U" of 36 numbers each; the tables are the invented ones. Prints
 * "pairing <name> <ok|reason> <checked> <usable> <patches> <corr> <err>". */
static int read_vec(FILE *f, const char *tag, double *v) {
	char t[8];
	int j;
	if (fscanf(f, "%7s", t) != 1 || strcmp(t, tag) != 0)
		return 0;
	for (j = 0; j < CQ_DUAL_NB; j++)
		if (fscanf(f, "%lf", &v[j]) != 1)
			return 0;
	return 1;
}

static void pairing_cases(const char *path) {
	FILE *f = fopen(path, "r");
	char kw[16], name[128];
	int n, i;
	if (f == NULL) {
		printf("pairing_cases unreadable\n");
		return;
	}
	while (fscanf(f, "%15s %127s %d", kw, name, &n) == 3 && strcmp(kw, "case") == 0 && n > 0) {
		cq_dual_cal c;
		cq_dual_pairing_ev ev;
		double *L = (double *)malloc(sizeof(double) * CQ_DUAL_NB * (size_t)n);
		double *U = (double *)malloc(sizeof(double) * CQ_DUAL_NB * (size_t)n);
		const char *why;
		int ok = L != NULL && U != NULL;
		invented(&c);
		ok = ok && read_vec(f, "W", c.W) && read_vec(f, "T", c.T) && read_vec(f, "E", c.E);
		for (i = 0; ok && i < n; i++)
			ok = read_vec(f, "L", L + i * CQ_DUAL_NB);
		for (i = 0; ok && i < n; i++)
			ok = read_vec(f, "U", U + i * CQ_DUAL_NB);
		if (!ok) {
			printf("pairing %s unreadable\n", name);
			free(L);
			free(U);
			break;
		}
		why = cq_dual_pairing(&c, n, L, U, &ev);
		printf("pairing %s %s %d %d %d %.17g %.17g\n", name, why == NULL ? "ok" : why, ev.checked,
		       ev.usable, ev.patches, ev.correlation, ev.median_ratio_error);
		free(L);
		free(U);
	}
	fclose(f);
}

/* The cut (after 4.3.54: the whole span less CQ_DUAL_EDGE_STEPS) on cases
 * from a file named by CQ_DUAL_CUT_CASES (tests/test_uv_pass_rule.py writes
 * it): per case "cut <name> <ncell> <nlamp> <nuv>", then "C" and 2 x ncell
 * ints (first reading, count), "P" and nlamp lamp positions, "Q" and nuv UV
 * positions, then nuv lines "U" of 36 numbers. Prints "cutcase <name>
 * <ok|reason> <flatness> <window flatness> <counts...> | <the first band of each patch>". */
static int read_n(FILE *f, const char *tag, double *v, int n) {
	char t[8];
	int j;
	if (fscanf(f, "%7s", t) != 1 || strcmp(t, tag) != 0)
		return 0;
	for (j = 0; j < n; j++)
		if (fscanf(f, "%lf", &v[j]) != 1)
			return 0;
	return 1;
}

static void cut_cases(const char *path) {
	FILE *f = fopen(path, "r");
	char kw[16], name[128];
	int nc, nl, nu, i, k;
	if (f == NULL) {
		printf("cut_cases unreadable\n");
		return;
	}
	while (fscanf(f, "%15s %127s %d %d %d", kw, name, &nc, &nl, &nu) == 5 && strcmp(kw, "cut") == 0
	       && nc > 0 && nl > 0 && nu > 0) {
		int (*cells)[2] = malloc(sizeof(int) * 2 * (size_t)nc);
		int *counts = malloc(sizeof(int) * (size_t)nc);
		double *cv = malloc(sizeof(double) * 2 * (size_t)nc);
		double *lp = malloc(sizeof(double) * (size_t)nl), *up = malloc(sizeof(double) * (size_t)nu);
		double *uv = malloc(sizeof(double) * CQ_DUAL_NB * (size_t)nu);
		double *out = malloc(sizeof(double) * CQ_DUAL_NB * (size_t)nc);
		const char *why;
		int ok = cells && counts && cv && lp && up && uv && out;
		ok = ok && read_n(f, "C", cv, 2 * nc) && read_n(f, "P", lp, nl) && read_n(f, "Q", up, nu);
		for (i = 0; ok && i < nu; i++)
			ok = read_vec(f, "U", uv + i * CQ_DUAL_NB);
		if (!ok) {
			printf("cutcase %s unreadable\n", name);
			break;
		}
		for (k = 0; k < nc; k++) {
			cells[k][0] = (int)cv[2 * k];
			cells[k][1] = (int)cv[2 * k + 1];
		}
		for (k = 0; k < nc; k++)
			counts[k] = -1;
		why = cq_dual_cut(CQ_DUAL_NB, nc, (const int (*)[2])cells, nl, lp, nu, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cutcase %s %s %.17g %.17g", name, why == NULL ? "ok" : why,
		       cq_dual_flatness(CQ_DUAL_NB, nc, (const int (*)[2])cells, lp, nu, up, uv, CQ_DUAL_TRIM),
		       cq_dual_window_flatness(CQ_DUAL_NB, nc, (const int (*)[2])cells, lp, nu, up, uv,
		                               CQ_DUAL_EDGE_STEPS));
		for (k = 0; k < nc; k++)
			printf(" %d", counts[k]);
		printf(" |");
		for (k = 0; k < nc; k++)
			printf(" %.17g", counts[k] > 0 ? out[k * CQ_DUAL_NB] : 0.0);
		printf("\n");
		{	/* 4.3.118: the per-patch UV windows for the log, both window kinds */
			cq_dual_wstat *ws = malloc(sizeof(cq_dual_wstat) * (size_t)nc);
			double edges[2] = { CQ_DUAL_EDGE_STEPS, -1.0 };
			int e;
			for (e = 0; ws != NULL && e < 2; e++) {
				int got = cq_dual_window_stats(CQ_DUAL_NB, nc, (const int (*)[2])cells, nl, lp,
				                               nu, up, uv, edges[e], CQ_DUAL_TRIM, ws);
				printf("wstats %s %d %d", name, e, got);
				for (k = 0; k < got; k++)
					printf(" %.17g %.17g %d %.17g %.17g %d %.17g %.17g", ws[k].lo, ws[k].hi,
					       ws[k].n_used, ws[k].mean_used, ws[k].sd_used, ws[k].n_inner,
					       ws[k].mean_inner, ws[k].sd_inner);
				printf("\n");
			}
			free(ws);
		}
		free(cells); free(counts); free(cv); free(lp); free(up); free(uv); free(out);
	}
	fclose(f);
}

/* The alignment (second fix round of 2026-11-21) on cases from a file named by
 * CQ_DUAL_ALIGN_CASES (tests/test_uv_pass_rule.py writes it): per case "align
 * <name> <nlamp> <nuv> <lo> <hi>", then "P" nlamp lamp positions, "S" nlamp
 * lamp signals, "Q" nuv UV positions, "V" nuv UV signals. Prints "aligncase
 * <name> <ok|reason> <offset> <rise>". */
static void align_cases(const char *path) {
	FILE *f = fopen(path, "r");
	char kw[16], name[128];
	int nl, nu;
	double lo, hi;
	if (f == NULL) {
		printf("align_cases unreadable\n");
		return;
	}
	while (fscanf(f, "%15s %127s %d %d %lf %lf", kw, name, &nl, &nu, &lo, &hi) == 6
	       && strcmp(kw, "align") == 0 && nl > 0 && nu > 0) {
		double *lp = malloc(sizeof(double) * (size_t)nl), *ls = malloc(sizeof(double) * (size_t)nl);
		double *up = malloc(sizeof(double) * (size_t)nu), *us = malloc(sizeof(double) * (size_t)nu);
		double off = 0.0, rise = 0.0;
		const char *why;
		if (!(lp && ls && up && us && read_n(f, "P", lp, nl) && read_n(f, "S", ls, nl)
		      && read_n(f, "Q", up, nu) && read_n(f, "V", us, nu))) {
			printf("aligncase %s unreadable\n", name);
			break;
		}
		why = cq_dual_align(nl, lp, ls, nu, up, us, lo, hi, &off, &rise);
		printf("aligncase %s %s %.17g %.17g\n", name, why == NULL ? "ok" : why, off, rise);
		free(lp); free(ls); free(up); free(us);
	}
	fclose(f);
}

/* The window's harm (4.3.118, issue 226) on cases from a file named by
 * CQ_DUAL_HARM_CASES (tests/test_4418_226_window_harm.py writes it): per case
 * "harm <name> <n>", then n lines "L", n lines "U" (the averaged UV), n lines
 * "I" (the inner window's UV) of 36 numbers, "N" with n counts and "F" with the
 * window flatness (< 0: not judged); the invented calibration, scale 1.137.
 * Prints "harmcase <name> <harm> <M1> <M2> <judged> <by> <verdict>"
 * and per patch "harmlab <name> <i> <L*> <a*> <b*> <dE00 L vs I>". */
static void harm_cases(const char *path) {
	FILE *f = fopen(path, "r");
	char kw[16], name[128];
	int n, i;
	if (f == NULL) {
		printf("harm_cases unreadable\n");
		return;
	}
	while (fscanf(f, "%15s %127s %d", kw, name, &n) == 3 && strcmp(kw, "harm") == 0 && n > 0) {
		cq_dual_cal c;
		double *L = malloc(sizeof(double) * CQ_DUAL_NB * (size_t)n);
		double *U = malloc(sizeof(double) * CQ_DUAL_NB * (size_t)n);
		double *I = malloc(sizeof(double) * CQ_DUAL_NB * (size_t)n);
		double *cn = malloc(sizeof(double) * (size_t)n);
		int *cnt = malloc(sizeof(int) * (size_t)n);
		double h, h1, h2, wf = NAN;
		int ok = L && U && I && cn && cnt, nj = -1;
		const char *by = "", *v;
		invented(&c);
		for (i = 0; ok && i < n; i++)
			ok = read_vec(f, "L", L + i * CQ_DUAL_NB);
		for (i = 0; ok && i < n; i++)
			ok = read_vec(f, "U", U + i * CQ_DUAL_NB);
		for (i = 0; ok && i < n; i++)
			ok = read_vec(f, "I", I + i * CQ_DUAL_NB);
		ok = ok && read_n(f, "N", cn, n) && read_n(f, "F", &wf, 1);
		if (!ok) {
			printf("harm %s unreadable\n", name);
			free(L); free(U); free(I); free(cn); free(cnt);
			break;
		}
		for (i = 0; i < n; i++)
			cnt[i] = (int)cn[i];
		h = cq_dual_window_harm(&c, 1.137, n, L, U, I, cnt, &h1, &h2, &nj);
		v = cq_dual_window_verdict(h, nj, n, wf < 0.0 ? (double)NAN : wf, &by);
		printf("harmcase %s %.17g %.17g %.17g %d %s %s\n", name, h, h1, h2, nj, by,
		       v == NULL ? "ok" : v);
		for (i = 0; i < n; i++) {
			double a[3], b[3];
			cq_dual_spec_lab(L + i * CQ_DUAL_NB, a);
			cq_dual_spec_lab(I + i * CQ_DUAL_NB, b);
			printf("harmlab %s %d %.17g %.17g %.17g %.17g\n", name, i, a[0], a[1], a[2],
			       cq_dual_de00(a, b));
		}
		free(L); free(U); free(I); free(cn); free(cnt);
	}
	fclose(f);
}

/* The inner window's guard (review N3): cases from CQ_DUAL_INNER_CASES, per
 * case "inner <name> <ncell> <nlamp> <nuv>", then "C" with 2*ncell numbers
 * (start, length), "P" the nlamp lamp positions, "Q" the nuv UV positions and
 * "V" their one-band values. Prints "innercase <name> <count> <mean> ...". */
static void inner_cases(const char *path) {
	FILE *f = fopen(path, "r");
	char kw[16], name[128];
	int nc, nl, nu, i;
	if (f == NULL) {
		printf("inner_cases unreadable\n");
		return;
	}
	while (fscanf(f, "%15s %127s %d %d %d", kw, name, &nc, &nl, &nu) == 5
	       && strcmp(kw, "inner") == 0 && nc > 0 && nl > 0 && nu > 0) {
		double *cd = malloc(sizeof(double) * 2 * (size_t)nc);
		int (*cells)[2] = malloc(sizeof(int[2]) * (size_t)nc);
		double *P = malloc(sizeof(double) * (size_t)nl);
		double *Q = malloc(sizeof(double) * (size_t)nu);
		double *V = malloc(sizeof(double) * (size_t)nu);
		double *out = malloc(sizeof(double) * (size_t)nc);
		int *cnt = malloc(sizeof(int) * (size_t)nc);
		int ok = cd && cells && P && Q && V && out && cnt;
		ok = ok && read_n(f, "C", cd, 2 * nc) && read_n(f, "P", P, nl)
		     && read_n(f, "Q", Q, nu) && read_n(f, "V", V, nu);
		if (ok) {
			for (i = 0; i < nc; i++) {
				cells[i][0] = (int)cd[2 * i];
				cells[i][1] = (int)cd[2 * i + 1];
			}
			cq_dual_inner(1, nc, (const int (*)[2])cells, nl, P, nu, Q, V, CQ_DUAL_TRIM,
			              out, cnt);
			printf("innercase %s", name);
			for (i = 0; i < nc; i++)
				printf(" %d %.17g", cnt[i], out[i]);
			printf("\n");
		} else
			printf("inner %s unreadable\n", name);
		free(cd); free(cells); free(P); free(Q); free(V); free(out); free(cnt);
		if (!ok)
			break;
	}
	fclose(f);
}

int main(void) {
	cq_dual_cal c;
	double L[CQ_DUAL_NB], U[CQ_DUAL_NB], m1[CQ_DUAL_NB], m2[CQ_DUAL_NB];
	int p, j;
	const char *why;

	invented(&c);
	printf("check %s\n", cq_dual_check(&c) == NULL ? "ok" : cq_dual_check(&c));
	for (p = 0; p < 5; p++) {
		patch(p, L, U);
		why = cq_dual_patch(&c, 1.137, L, U, m1, m2);
		printf("patch %d %s", p, why == NULL ? "ok" : why);
		for (j = 0; j < CQ_DUAL_NB; j++)
			printf(" %.17g", m1[j]);
		for (j = 0; j < CQ_DUAL_NB; j++)
			printf(" %.17g", m2[j]);
		printf("\n");
	}
	/* refusals */
	patch(0, L, U);
	printf("scale_nan %s\n", cq_dual_patch(&c, NAN, L, U, m1, m2));
	printf("scale_big %s\n", cq_dual_patch(&c, 5.0, L, U, m1, m2));
	c.have_uv_tile = 0;
	printf("no_uv_tile %s\n", cq_dual_patch(&c, 1.1, L, U, m1, m2));
	c.have_uv_tile = 1;
	c.kA[0] = 1e-4;
	printf("table_out_of_band %s\n", cq_dual_check(&c));
	invented(&c);
	memset(c.kA, 0, sizeof(c.kA));
	memset(c.kD, 0, sizeof(c.kD));
	printf("no_tables %s\n", cq_dual_check(&c));
	invented(&c);
	L[3] = NAN;
	printf("nan_value %s\n", cq_dual_patch(&c, 1.1, L, U, m1, m2));
	/* review 2026-11-18 S2: the UV LED did not light at calibration */
	invented(&c);
	for (j = 0; j < CQ_DUAL_NB; j++)
		c.T[j] *= 0.001;
	printf("tile_dark %s\n", cq_dual_check(&c));
	invented(&c);

	/* the cut: 12 patches of 10 lamp readings, a UV pass of 6 per patch back */
	{
		int cells[12][2], counts[12], k, nl = 120, nu = 72;
		double lp[120], up[72], uv[72 * CQ_DUAL_NB], out[12 * CQ_DUAL_NB];
		for (k = 0; k < 12; k++) { cells[k][0] = k * 10; cells[k][1] = 10; }
		for (k = 0; k < nl; k++) lp[k] = k * 7.0;
		for (k = 0; k < nu; k++) {
			int pp;
			up[k] = (nu - 1 - k + 0.5) * (70.0 / 6.0);
			pp = (int)(up[k] / 70.0);
			if (pp > 11) pp = 11;
			for (j = 0; j < CQ_DUAL_NB; j++) uv[k * CQ_DUAL_NB + j] = pp + 1.0;
		}
		why = cq_dual_cut(CQ_DUAL_NB, 12, (const int (*)[2])cells, nl, lp, nu, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cut %s", why == NULL ? "ok" : why);
		for (k = 0; k < 12; k++) printf(" %.17g:%d", out[k * CQ_DUAL_NB], counts[k]);
		printf("\n");
		/* the second pass stopped half way */
		why = cq_dual_cut(CQ_DUAL_NB, 12, (const int (*)[2])cells, nl, lp, 36, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cut_half %s\n", why == NULL ? "ok" : why);
		for (k = 0; k < nu; k++) up[k] = 0.0;
		why = cq_dual_cut(CQ_DUAL_NB, 12, (const int (*)[2])cells, nl, lp, nu, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cut_no_ruler %s\n", why == NULL ? "ok" : why);
		/* review 2026-11-18 S3: the alignment measure and its gate. A
		 * little invented noise inside each cell; then the same pass half a
		 * pitch off (the instrument lifted between the passes). */
		for (k = 0; k < nu; k++) {
			int pp;
			up[k] = (nu - 1 - k + 0.5) * (70.0 / 6.0);
			pp = (int)(up[k] / 70.0);
			if (pp > 11) pp = 11;
			for (j = 0; j < CQ_DUAL_NB; j++)
				uv[k * CQ_DUAL_NB + j] = (pp % 2 ? 3.0 : 1.0) + 0.5 * pp + 0.01 * sin(k * 1.7 + j);
		}
		printf("flat %.17g\n", cq_dual_flatness(CQ_DUAL_NB, 12, (const int (*)[2])cells, lp, nu, up, uv,
		                                        CQ_DUAL_TRIM));
		why = cq_dual_cut(CQ_DUAL_NB, 12, (const int (*)[2])cells, nl, lp, nu, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cut_aligned %s\n", why == NULL ? "ok" : why);
		for (k = 0; k < nu; k++) {	/* what is under the aperture is half a pitch on */
			int pp = (int)((up[k] + 35.0) / 70.0);
			if (pp > 11) pp = 11;
			for (j = 0; j < CQ_DUAL_NB; j++)
				uv[k * CQ_DUAL_NB + j] = (pp % 2 ? 3.0 : 1.0) + 0.5 * pp + 0.01 * sin(k * 1.7 + j);
		}
		printf("flat_half %.17g\n", cq_dual_flatness(CQ_DUAL_NB, 12, (const int (*)[2])cells, lp, nu, up, uv,
		                                             CQ_DUAL_TRIM));
		why = cq_dual_cut(CQ_DUAL_NB, 12, (const int (*)[2])cells, nl, lp, nu, up, uv,
		                  CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, CQ_DUAL_EDGE_STEPS, out, counts);
		printf("cut_half_pitch %s\n", why == NULL ? "ok" : why);
	}
	if (getenv("CQ_DUAL_PAIRING_CASES") != NULL)
		pairing_cases(getenv("CQ_DUAL_PAIRING_CASES"));
	if (getenv("CQ_DUAL_CUT_CASES") != NULL)
		cut_cases(getenv("CQ_DUAL_CUT_CASES"));
	if (getenv("CQ_DUAL_HARM_CASES") != NULL)
		harm_cases(getenv("CQ_DUAL_HARM_CASES"));
	if (getenv("CQ_DUAL_INNER_CASES") != NULL)
		inner_cases(getenv("CQ_DUAL_INNER_CASES"));
	if (getenv("CQ_DUAL_ALIGN_CASES") != NULL)
		align_cases(getenv("CQ_DUAL_ALIGN_CASES"));
	printf("align_consts %.17g %.17g %d %.17g %.17g\n", (double)CQ_DUAL_ALIGN_SPAN,
	       (double)CQ_DUAL_ALIGN_STEP, CQ_DUAL_ALIGN_MIN_READINGS, (double)CQ_DUAL_MAX_OFFSET,
	       (double)CQ_DUAL_MIN_RISE);
	printf("edge_steps %.17g trim %.17g min_uv %d max_edge_flatness %.17g few_uv %d max_few %d\n", (double)CQ_DUAL_EDGE_STEPS,
	       (double)CQ_DUAL_TRIM, CQ_DUAL_MIN_UV, (double)CQ_DUAL_MAX_EDGE_FLATNESS,
	       CQ_DUAL_FEW_UV, CQ_DUAL_MAX_FEW);
	printf("ALL DONE\n");
	return 0;
}
