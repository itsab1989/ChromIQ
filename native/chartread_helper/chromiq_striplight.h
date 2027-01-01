/* CHROMIQ FILE (not ArgyllCMS). 4.3.148 (issue 230): the light along the row of a
 * strip read by hand, and what ArgyllCMS's recogniser saw in it, for every
 * instrument whose strips ArgyllCMS cuts into patches itself (i1Pro, i1Pro 2,
 * i1Pro 3, ColorMunki). ChromIQ's helper arms it around one read_strip and
 * takes it afterwards; the drivers only hand over copies of what they have in
 * hand. Nothing here is fed back into a reading, and nothing touches USB.
 * The ruler's own record (cq_ruler.h) is apart from this and unchanged.
 * One instrument, one reading at a time: one record.
 * AGPL-3.0 like the rest of ChromIQ's helper code (see License.txt). */
#ifndef CHROMIQ_STRIPLIGHT_H
#define CHROMIQ_STRIPLIGHT_H
#include "cq_ruler.h"

/* The helper: on (1) just before a read_strip, off (0) after it. */
void cq_strip_light_arm(int on);
/* The helper: 1 when the recogniser saw the reading; *out then owns its
 * buffers (cq_ruler_rec_clear). Only its trace, cut, recogniser, readings and
 * inttime fields mean anything: there is no ruler in it. */
int cq_strip_light_take(cq_ruler_rec *out);

/* The drivers, each returning at once unless armed. */
void cq_strip_light_trace(double **meas, int nummeas, const double *maxval, int nraw,
                          int domain, double inttime);
/* the stretches pat[0..npat-1] of *size* bytes, first reading and count at
 * byte *o_ss* and *o_no* (each driver has its own patch struct) */
void cq_strip_light_stretches(const void *pat, size_t size, size_t o_ss, size_t o_no,
                              int npat, int need, double lo, double hi, double thresh);
void cq_strip_light_cut(int pix, int ss, int no, int domain);

#endif /* CHROMIQ_STRIPLIGHT_H */
