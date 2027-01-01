/* CHROMIQ FILE (not ArgyllCMS): see chromiq_striplight.h.
 * AGPL-3.0 like the rest of ChromIQ's helper code (see License.txt). */
#include "chromiq_striplight.h"

static int armed = 0;
static cq_ruler_rec rec;

void cq_strip_light_arm(int on) {
	if (on)
		cq_ruler_rec_clear(&rec);
	armed = on;
}

int cq_strip_light_take(cq_ruler_rec *out) {
	if (!rec.valid) {
		memset(out, 0, sizeof(*out));
		return 0;
	}
	*out = rec;
	memset(&rec, 0, sizeof(rec));
	return 1;
}

void cq_strip_light_trace(double **meas, int nummeas, const double *maxval, int nraw,
                          int domain, double inttime) {
	if (!armed)
		return;
	cq_ruler_rec_clear(&rec);		/* a second look at the same strip: the last one counts */
	rec.valid = 1;
	rec.readings = nummeas;
	rec.inttime = inttime;
	cq_ruler_rec_trace(&rec, meas, nummeas, maxval, nraw, domain);
}

void cq_strip_light_stretches(const void *pat, size_t size, size_t o_ss, size_t o_no,
                              int npat, int need, double lo, double hi, double thresh) {
	int i;
	if (!armed || !rec.valid || pat == NULL)
		return;
	rec.nseg = npat;
	rec.seg_need = need;
	rec.seg_lo = lo;
	rec.seg_hi = hi;
	rec.seg_thresh = thresh;
	for (i = 0; i < npat && i < CQ_RULER_MAXPATCH; i++) {
		const char *q = (const char *)pat + (size_t)i * size;
		memcpy(&rec.seg_ss[i], q + o_ss, sizeof(int));
		memcpy(&rec.seg_no[i], q + o_no, sizeof(int));
	}
}

void cq_strip_light_cut(int pix, int ss, int no, int domain) {
	if (armed && rec.valid)
		cq_ruler_rec_cut(&rec, pix, ss, no, domain);
}
