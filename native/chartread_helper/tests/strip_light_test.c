/* strip_light_test (4.3.148, issue 230): the REAL recognisers of the four
 * instruments whose strips ArgyllCMS cuts into patches itself, on invented
 * strips, with ChromIQ's copy of a strip's light off and armed
 * (chromiq_striplight.h). One "VALUES" line per strip and instrument: the code
 * returned and a sum over every bit of every patch value; it must be the same
 * off and armed, and the same as a build without the copies prints
 * (-DCQ_BASE). One "LIGHT" line: the record. No USB at all.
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
#include "i1pro3.h"
#include "i1pro3_imp.h"
#include "munki.h"
#include "munki_imp.h"
#ifndef CQ_BASE
#include "chromiq_striplight.h"
#endif

#define NRAW 128
#define MAXP 30

static unsigned int seed = 1;
static double rnd(void) {		/* the same numbers on every platform */
	seed = seed * 1103515245u + 12345u;
	return ((seed >> 16) & 0x7fff) / 32768.0;
}

static unsigned long long sum_of(double **v, int n, int from) {
	unsigned long long h = 1469598103934665603ULL;
	int i, j, k;
	for (i = 0; i < n; i++)
		for (j = from; j < NRAW; j++) {
			unsigned char b[sizeof(double)];
			memcpy(b, &v[i][j], sizeof(double));
			for (k = 0; k < (int)sizeof(double); k++)
				h = (h ^ b[k]) * 1099511628211ULL;
		}
	return h;
}

/* white, n patches of *len* readings, white. paper 0: no white at the ends;
 * same 1: every patch has the same colour (nothing to find) */
static int strip(double **mm, int n, int len, int paper, int same) {
	int t = 0, i, j, k;
	double c[3];
	seed = 7;
	for (k = -1; k <= n; k++) {
		int l = k < 0 || k == n ? (paper ? 60 : 0) : len;
		if (k < 0 || k == n)
			c[0] = c[1] = c[2] = 1.0;
		else if (!same || k == 0)
			for (j = 0; j < 3; j++)
				c[j] = 0.1 + 0.8 * rnd();
		for (i = 0; i < l; i++, t++) {
			mm[t][-1] = 0.0;
			for (j = 0; j < NRAW; j++)
				mm[t][j] = 20000.0 * c[j < 40 ? 0 : j < 80 ? 1 : 2] * (1.0 + 0.002 * rnd());
		}
	}
	return t;
}

static void light(const char *inst, const char *what) {
#ifndef CQ_BASE
	cq_ruler_rec r;
	if (!cq_strip_light_take(&r)) {
		printf("%s %s LIGHT none\n", inst, what);
		return;
	}
	printf("%s %s LIGHT readings=%d points=%d step=%d found=%d need=%d cut=%d ms=%.3f"
	       " first=%u,%u,%u changes=%d\n", inst, what, r.readings, r.ntrace, r.trace_step,
	       r.nseg, r.seg_need, r.ncut, r.inttime * 1000.0, r.ntrace ? r.trace[0] : 0,
	       r.ntrace ? r.trace[1] : 0, r.ntrace ? r.trace[2] : 0, r.nch);
	cq_ruler_rec_clear(&r);
#endif
}

int main(void) {
	static const struct { const char *what; int n, len, paper, same; } S[] = {
		{ "good", 21, 30, 1, 0 }, { "one_colour", 21, 30, 1, 1 }, { "no_paper", 21, 30, 0, 0 },
		{ "quick", 21, 5, 1, 0 }, { "long", 30, 60, 1, 0 } };
	double **mm = dmatrix(0, 2999, -1, NRAW-1), **pa = dmatrix(0, MAXP-1, -1, NRAW-1);
	i1pro *p1 = (i1pro *)calloc(1, sizeof(i1pro)), *p2 = (i1pro *)calloc(1, sizeof(i1pro));
	i1pro3 *p3 = (i1pro3 *)calloc(1, sizeof(i1pro3));
	munki *mk = (munki *)calloc(1, sizeof(munki));
	int s, pass;
	p1->log = p2->log = p3->log = mk->log = new_a1log_d(NULL);
	p1->dtype = instI1Pro;
	p2->dtype = instI1Pro2;
	p3->dtype = instI1Pro3;
	mk->dtype = instColorMunki;
	if (add_i1proimp(p1) != I1PRO_OK || add_i1proimp(p2) != I1PRO_OK
	 || add_i1pro3imp(p3) != I1PRO3_OK || add_munkiimp(mk) != MUNKI_OK)
		return 2;
	((i1proimp *)p1->m)->nraw = ((i1proimp *)p2->m)->nraw = NRAW;
	((i1pro3imp *)p3->m)->nraw = ((munkiimp *)mk->m)->nraw = NRAW;
	((i1proimp *)p1->m)->scan_toll_ratio = ((i1proimp *)p2->m)->scan_toll_ratio = 1.0;
	((i1pro3imp *)p3->m)->scan_toll_ratio = ((munkiimp *)mk->m)->scan_toll_ratio = 1.0;
	((i1proimp *)p1->m)->c_inttime = 0.0049;
	((i1proimp *)p2->m)->c_inttime = 0.0049;
	for (pass = 0; pass < 2; pass++) {			/* off, then armed */
		for (s = 0; s < (int)(sizeof(S) / sizeof(S[0])); s++) {
			int k, n = S[s].n, t = strip(mm, n, S[s].len, S[s].paper, S[s].same);
			for (k = 0; k < 4; k++) {
				static const char *nm[] = { "i1pro", "i1pro2", "i1pro3", "colormunki" };
				i1pro3_patch pt[MAXP];
				int f = 0, ev;
				char in[32];
				unsigned long long h;
				memset(pt, 0, sizeof(pt));
#ifndef CQ_BASE
				cq_strip_light_arm(pass);
#endif
				if (k < 2)
					ev = i1pro_extract_patches_multimeas(k ? p2 : p1, &f, pa, n, mm, t, NULL, 1e9, 0.0049);
				else if (k == 2)
					ev = i1pro3_locate_patches(p3, pt, n, mm, t, NULL);
				else
					ev = munki_extract_patches_multimeas(mk, &f, pa, n, mm, t, 0.0049);
				h = ev != 0 ? 0 : k == 2 ? 0 : sum_of(pa, n, 0);
				if (k == 2 && ev == 0) {
					int i;
					for (h = 17, i = 0; i < n; i++)
						h = h * 1000003ULL + (unsigned)pt[i].ss * 4099u + (unsigned)pt[i].no;
				}
				printf("%s %s VALUES %x %d %llx\n", nm[k], S[s].what, ev, f, h);
				snprintf(in, sizeof(in), "%s", nm[k]);
#ifndef CQ_BASE
				cq_strip_light_arm(0);
				light(in, S[s].what);
#endif
			}
		}
#ifdef CQ_BASE
		break;
#endif
		printf("----\n");
	}
	return 0;
}
