/* CHROMIQ: the i1Pro 2 "table scan" (X-Rite i1iO 2, study, 2026-11-16).
 * The code; the description, the recorded bytes and the API are in
 * cq_tscan.h. ChromIQ's own file, not part of ArgyllCMS; included ONCE, at
 * the end of i1pro_imp.c (its static trigger and read functions are used),
 * after the light sequences (cq_lights_seq_off_slow is reused, byte for byte
 * the recorded OFF_SLOW). scripts/vendor_instlib.py never writes this file.
 *
 * Off (the helper not started with --i1io-table-scan) nothing here is ever
 * called: no Argyll code path reaches it. */

#include "cq_tscan.h"

int i1pro2_cq_tscan_lampoff_ms_for_test = 0;
int i1pro2_cq_tscan_lightsoff_ms_for_test = 0;
int i1pro2_cq_tscan_noproc_for_test = 0;

/* The one helper process has one instrument; when the last lights-off of
 * this pass ended (0 = none since the last fire). */
static unsigned int cq_tscan_off_end = 0;

static i1proimp *cq_tscan_m(void *pp) {
	i1pro *p = (i1pro *)pp;
	if (p == NULL || p->dtype != instI1Pro2 || !p->inited || p->icom == NULL)
		return NULL;
	return (i1proimp *)p->m;
}

int i1pro2_cq_tscan_lights_off(void *pp) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_tscan_m(pp);
	unsigned char pbuf[4];
	int wbytes = 0, se;
	int size = (int)sizeof(cq_lights_seq_off_slow);
	if (m == NULL)
		return ICOM_SYS;
	int2buf(pbuf, size);
	se = p->icom->usb_control(p->icom,
		               IUSB_ENDPOINT_OUT | IUSB_REQ_TYPE_VENDOR | IUSB_REQ_RECIP_DEVICE,
	                   0xD6, 0, 0, pbuf, 4, NULL, 0.25);
	if (icoms2i1pro_err(se) == I1PRO_OK)
		se = p->icom->usb_write(p->icom, NULL, 0x03, (unsigned char *)cq_lights_seq_off_slow,
		                        size, &wbytes, 0.25);
	/* the quiet time counts from the END of the write, done or not */
	if ((cq_tscan_off_end = msec_time()) == 0)
		cq_tscan_off_end = 1;
	if (icoms2i1pro_err(se) == I1PRO_OK && wbytes != size)
		se = ICOM_SHORT;
	return icoms2i1pro_err(se) == I1PRO_OK ? 0 : se;
}

int i1pro2_cq_tscan_ready(void *pp, int nread, int *wait_ms, char *why, int whylen) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_tscan_m(pp);
	i1pro_state *s;
	int lampoff = i1pro2_cq_tscan_lampoff_ms_for_test > 0
	            ? i1pro2_cq_tscan_lampoff_ms_for_test : CQ_TSCAN_LAMPOFF_MS;
	int lightsoff = i1pro2_cq_tscan_lightsoff_ms_for_test > 0
	              ? i1pro2_cq_tscan_lightsoff_ms_for_test : CQ_TSCAN_LIGHTSOFF_MS;
	int w = 0, since;
	time_t now = time(NULL);

	if (wait_ms != NULL)
		*wait_ms = 0;
#define CQ_TS_NO(txt) do { if (why != NULL && whylen > 0) { strncpy(why, txt, whylen - 1); why[whylen - 1] = '\0'; } return -1; } while (0)
	if (m == NULL)
		CQ_TS_NO("not an open i1Pro 2");
	if (m->cq_lights != 0 || m->cq_ruler_on)
		CQ_TS_NO("the lights or ruler Beta is in use");
	if (nread < CQ_TSCAN_NMIN || nread > CQ_TSCAN_NMAX)
		CQ_TS_NO("reading count out of range");
	s = &m->ms[m->mmode];
	if (!s->reflective || !s->scan || s->emiss || s->trans || s->flash || m->uv_en)
		CQ_TS_NO("not in reflective strip mode");
	if (!s->cal_valid)
		CQ_TS_NO("not calibrated");
	if ((now - s->cfdate) > (WCALTOUT - CQ_TSCAN_CAL_SPARE_S))
		CQ_TS_NO("the calibration is about to expire");
	if (m->trig_thread != NULL && m->tr_t2 == 0)
		CQ_TS_NO("a trigger is still pending");
	if (cq_tscan_off_end == 0)
		CQ_TS_NO("the lights-off of this pass was not sent");
#undef CQ_TS_NO
	since = (int)(msec_time() - m->llamponoff);
	if (since < lampoff && lampoff - since > w)
		w = lampoff - since;
	since = (int)(msec_time() - cq_tscan_off_end);
	if (since < lightsoff && lightsoff - since > w)
		w = lightsoff - since;
	if (wait_ms != NULL)
		*wait_ms = w;
	if (why != NULL && whylen > 0)
		why[0] = '\0';
	(void)p;
	return w > 0 ? 0 : 1;
}

/* One 0xD4 exactly as recorded, through ArgyllCMS's own delayed trigger
 * (the read is submitted first, the trigger thread sends the 0xD4 as soon as
 * it is pending). No lamp-off sleep, no lights, no ruler bits. */
static i1pro_code cq_tscan_trigger(i1pro *p, int lampclocks, int nmeas, int flags2) {
	i1proimp *m = (i1proimp *)p->m;
	m->intclkp = m->intclkp2;
	m->subclkdiv = m->subclkdiv2;
	m->subtmode = 0;
	m->c_intclocks = CQ_TSCAN_INTCLOCKS;
	m->c_lampclocks = lampclocks;
	m->c_nummeas = nmeas;
	m->c_measmodeflags = I1PRO_MMF_LOWGAIN | (lampclocks > 0 ? 0 : I1PRO_MMF_NOLAMP);
	m->c_measmodeflags2 = flags2;
	m->c_inttime = CQ_TSCAN_INTCLOCKS * m->intclkp;
	m->c_lamptime = lampclocks * m->subclkdiv * m->intclkp;
	usb_reinit_cancel(&m->rd_sync);
	return i1pro2_triggermeasure(p, TRIG_DELAY);
}

void cq_tscan_rec_clear(cq_tscan_rec *r) {
	if (r == NULL)
		return;
	free(r->raw_dark);
	free(r->raw_lit);
	free(r->spec);
	free(r->rec_spec);
	memset(r, 0, sizeof(*r));
}

/* The highest raw value of the pass, and whether it is a saturated one. */
void cq_tscan_level(void *pp, cq_tscan_rec *r, int gain) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = (i1proimp *)p->m;
	int nsb = m->nsen * 2, i, j;
	for (i = 0; i < r->ngot; i++) {
		for (j = 0; j < m->nsen; j++) {
			int v = (r->raw_lit[i * nsb + 2 * j] << 8) | r->raw_lit[i * nsb + 2 * j + 1];
			/* a first i1Pro's values from maxpve on are slightly NEGATIVE ones
			 * (i1pro_sens_to_absraw), not saturated ones */
			if (p->dtype == instI1Pro && v >= m->maxpve)
				v -= 0x10000;
			if (v > r->maxraw)
				r->maxraw = v;
		}
	}
	r->saturated = r->maxraw >= (gain ? m->sens_sat1 : m->sens_sat0);
}

/* The processing of one pass: ArgyllCMS's own steps, as a strip read makes them
 * (shared by the i1Pro 2 and, since 4.3.122, the first i1Pro). *gain*: the gain
 * mode the pass was made with (always 0 for an i1Pro 2). */
static int cq_tscan_process(i1pro *p, cq_tscan_rec *r, double inttime, int gain, int npatch) {
	i1proimp *m = (i1proimp *)p->m;
	i1pro_state *s = &m->ms[m->mmode];
	i1pro_code ev;
	int i, j;

	cq_tscan_level(p, r, gain);
	{
		double *dark = dvectorz(-1, m->nraw - 1);
		double **mm = dmatrix(0, r->ngot - 1, -1, m->nraw - 1);
		double darkthresh = m->sens_dark + inttime * 900.0;
		double satthresh;
		if (gain)
			darkthresh *= m->highgain;
		r->nwav = m->nwav[m->highres];
		r->wl_short = m->wl_short[m->highres];
		r->wl_long = m->wl_long[m->highres];
		/* the dark of this pass (i1pro_dark_measure_2: average and checks) */
		r->dark_proc_ev = i1pro_dark_measure_2(p, dark, CQ_TSCAN_DARK_N, inttime, gain,
		                                       r->raw_dark, r->raw_dark_len);
		if ((ev = i1pro_sens_to_absraw(p, mm, r->raw_lit, r->ngot, inttime, gain, &darkthresh))
		                                                                   == I1PRO_OK) {
			i1pro_sub_absraw(p, r->ngot, inttime, gain, mm, dark);
			satthresh = i1pro_raw_to_absraw(p, gain ? m->sens_sat1 : m->sens_sat0, inttime, gain);
			/* ArgyllCMS's recogniser, on a copy: a cross-check only */
			if (npatch > 0 && npatch <= r->ngot) {
				double **cp = dmatrix(0, r->ngot - 1, -1, m->nraw - 1);
				double **pa = dmatrix(0, npatch - 1, -1, m->nraw - 1);
				int flags = 0;
				for (i = 0; i < r->ngot; i++)
					memcpy(&cp[i][-1], &mm[i][-1], sizeof(double) * (m->nraw + 1));
				r->npatch = npatch;
				r->rec_ev = i1pro_extract_patches_multimeas(p, &flags, pa, npatch, cp,
				                                            r->ngot, NULL, satthresh, inttime);
				if (r->rec_ev == I1PRO_OK && (flags & 3) == 0) {
					double **ps = dmatrix(0, npatch - 1, 0, r->nwav - 1);
					i1pro_absraw_to_abswav(p, m->highres, s->reflective, npatch, ps, pa);
					i1pro_scale_specrd(p, ps, npatch, ps);
					if ((r->rec_spec = (double *)malloc(sizeof(double) * npatch * r->nwav)) != NULL)
						for (i = 0; i < npatch; i++)
							memcpy(r->rec_spec + i * r->nwav, ps[i], sizeof(double) * r->nwav);
					free_dmatrix(ps, 0, npatch - 1, 0, r->nwav - 1);
				} else if (r->rec_ev == I1PRO_OK)
					r->rec_ev = (flags & 1) ? I1PRO_RD_READINCONS : I1PRO_RD_SENSORSATURATED;
				free_dmatrix(pa, 0, npatch - 1, -1, m->nraw - 1);
				free_dmatrix(cp, 0, r->ngot - 1, -1, m->nraw - 1);
			}
			/* every reading on its own (as i1pro_read_patches_2a) */
			{
				double **sp = dmatrix(0, r->ngot - 1, 0, r->nwav - 1);
				i1pro_absraw_to_abswav(p, m->highres, s->reflective, r->ngot, sp, mm);
				i1pro_scale_specrd(p, sp, r->ngot, sp);
				if ((r->spec = (double *)malloc(sizeof(double) * r->ngot * r->nwav)) != NULL)
					for (i = 0; i < r->ngot; i++)
						memcpy(r->spec + i * r->nwav, sp[i], sizeof(double) * r->nwav);
				free_dmatrix(sp, 0, r->ngot - 1, 0, r->nwav - 1);
			}
		} else
			r->lit_ev = ev;
		free_dmatrix(mm, 0, r->ngot - 1, -1, m->nraw - 1);
		free_dvector(dark, -1, m->nraw - 1);
	}
	return r->lit_ev == I1PRO_OK ? 0 : 1;
}

int i1pro2_cq_tscan_fire(void *pp, int nread, int npatch, cq_tscan_rec *r) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_tscan_m(pp);
	int nsb;

	memset(r, 0, sizeof(*r));
	r->t_fire = msec_time();
	r->nread = nread;
	r->dark_ev = r->lit_ev = r->misc_ev = I1PRO_INT_NOTCALIBRATED;
	if (m == NULL || nread < CQ_TSCAN_NMIN || nread > CQ_TSCAN_NMAX)
		return -1;		/* nothing was sent */
	nsb = m->nsen * 2;
	r->since_lamp_off_ms = r->t_fire - m->llamponoff;
	r->since_lights_off_ms = cq_tscan_off_end != 0 ? r->t_fire - cq_tscan_off_end : 0;
	cq_tscan_off_end = 0;		/* the next pass needs its own */

	r->raw_dark = (unsigned char *)calloc(CQ_TSCAN_DARK_N, nsb);
	r->raw_lit = (unsigned char *)calloc(nread, nsb);

	/* ---- from here on: no return before the lit trigger was attempted ---- */
	if (r->raw_dark == NULL)
		r->dark_ev = I1PRO_INT_MALLOC;
	else if ((r->dark_ev = cq_tscan_trigger(p, 0, CQ_TSCAN_DARK_N, CQ_TSCAN_FLAGS_DARK)) == I1PRO_OK) {
		/* The dark's read with a SHORT timeout (recorded: its data came 38-45 ms
		 * after the trigger): ArgyllCMS's own read would wait 2 s before giving
		 * up, and the lamp trigger after it is what the table is waiting for. */
		int rwbytes = 0, se;
		m->tr_t3 = msec_time();
		se = p->icom->usb_read(p->icom, &m->rd_sync, 0x82, r->raw_dark,
		                       CQ_TSCAN_DARK_N * nsb, &rwbytes, CQ_TSCAN_DARK_TOUT);
		m->tr_t7 = msec_time();
		if ((r->dark_ev = icoms2i1pro_err(se)) != I1PRO_OK && m->trig_rv != I1PRO_OK)
			r->dark_ev = m->trig_rv;
		else if (r->dark_ev == I1PRO_OK && rwbytes != CQ_TSCAN_DARK_N * nsb)
			r->dark_ev = I1PRO_HW_ME_SHORTREAD;
	}
	if (m->trig_thread != NULL) {
		m->trig_thread->del(m->trig_thread);	/* joins: its 0xD4 is out or failed */
		m->trig_thread = NULL;
	}
	r->dark_sent = m->tr_t2 != 0;
	r->t_dark_trig = m->tr_t1;
	r->t_dark_data = m->tr_t7;
	if (r->dark_ev == I1PRO_OK)
		r->raw_dark_len = CQ_TSCAN_DARK_N * nsb;

	if (r->raw_lit == NULL)
		r->lit_ev = I1PRO_INT_MALLOC;
	else if ((r->lit_ev = cq_tscan_trigger(p, CQ_TSCAN_LAMPCLOCKS, nread, CQ_TSCAN_FLAGS_LIT)) == I1PRO_OK)
		r->lit_ev = i1pro_readmeasurement(p, nread, 0, r->raw_lit, nread * nsb, NULL, i1p_norm);
	if (m->trig_thread != NULL) {
		m->trig_thread->del(m->trig_thread);
		m->trig_thread = NULL;
	}
	r->lit_sent = m->tr_t2 != 0;
	r->t_lit_trig = m->tr_t1;
	r->t_lit_data = m->tr_t7;
	/* ---- the lamp trigger has been attempted ---- */

	if (r->lit_ev == I1PRO_OK) {
		r->ngot = nread;
		r->raw_lit_len = nread * nsb;
	}
	/* The status read i1Profiler makes after every pass (0xC9, 8 bytes in). */
	r->misc_ev = i1pro_getmisc(p, &r->misc[0], &r->misc[1], &r->misc[2], &r->misc[3], &r->misc[4]);
	r->t_misc = msec_time();

	if (r->dark_ev != I1PRO_OK || r->lit_ev != I1PRO_OK)
		return 1;
	if (i1pro2_cq_tscan_noproc_for_test)
		return 0;

	return cq_tscan_process(p, r, CQ_TSCAN_INTCLOCKS * m->intclkp2, 0, npatch);
}

/* ------------------------------------------------------------------------
 * 4.3.122: THE SAME PASS WITH A FIRST i1Pro (Rev A to D).
 *
 * NOT RECORDED: nobody has a recording of a row read with this instrument on
 * the table. It is made only of steps ArgyllCMS itself makes with it: the
 * clock mode (firmware 301 on), 0xC1 (the parameters) and 0xC0 (the trigger,
 * sent once the read is pending), the integration time and gain of its own
 * strip mode, and a fixed number of readings with the lamp and WITHOUT the
 * scan flag, which is how ArgyllCMS reads the white tile for 2.5 s in that
 * mode. The order is the i1Pro 2's: a short dark, then the lamp, then 0xC9.
 * The instrument has no lights, so nothing is sent for them. */

static struct {
	int set;				/* the clock mode of this pass is set */
	int intclocks, lampclocks;
	double inttime, lamptime;
} cq_ts1;

/* A calibration sets the clocks itself: the next ready chooses them again. */
void i1pro_cq_tscan_reset(void) {
	cq_ts1.set = 0;
}

static i1proimp *cq_tscan_m1(void *pp) {
	i1pro *p = (i1pro *)pp;
	if (p == NULL || p->dtype != instI1Pro || !p->inited || p->icom == NULL)
		return NULL;
	return (i1proimp *)p->m;
}

/* The clock mode for *inttime, as i1pro_trigger_one_measure() chooses it; done
 * here, before the table is told to move. */
static i1pro_code cq_tscan_clock1(i1pro *p, i1proimp *m, double inttime) {
	i1pro_code ev;
	m->intclkp = 68.0e-6;
	m->subclkdiv = 130;
	m->subtmode = 0;
	if (m->fwrev >= 301) {
		int mcmode, maxmcmode = 0, intclkusec = 0, flags = 0, tries = 0;
		for (mcmode = 1;; mcmode++) {
			if (++tries > 8)		/* never an endless loop on an odd answer */
				return I1PRO_INT_INTTOOSMALL;
			if ((ev = i1pro_setmcmode(p, mcmode)) != I1PRO_OK)
				return ev;
			if ((ev = i1pro_getmcmode(p, &maxmcmode, &mcmode, &m->subclkdiv, &intclkusec,
			                          &flags)) != I1PRO_OK)
				return ev;
			if (intclkusec <= 0 || m->subclkdiv <= 0)
				return I1PRO_INT_INTTOOSMALL;
			if (inttime >= (intclkusec * m->subclkdiv * 1e-6 * 0.99))
				break;
			if (mcmode >= maxmcmode)
				return I1PRO_INT_INTTOOSMALL;
		}
		m->c_mcmode = mcmode;
		m->intclkp = intclkusec * 1e-6;
		if (flags & 0x01)
			m->subtmode = 1;
	}
	return I1PRO_OK;
}

#ifndef CQ_LAMP_OFF_TIME	/* an i1pro_imp.c from before ChromIQ's own lamp wait (4.3.51) */
#define CQ_LAMP_OFF_TIME 1500
#endif

int i1pro_cq_tscan_ready(void *pp, int nread, int *wait_ms, double *int_ms, double *lamp_ms,
                         char *why, int whylen) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_tscan_m1(pp);
	i1pro_state *s;
	int lampoff, since;
	time_t now = time(NULL);

	if (wait_ms != NULL)
		*wait_ms = 0;
#define CQ_TS_NO(txt) do { if (why != NULL && whylen > 0) { strncpy(why, txt, whylen - 1); why[whylen - 1] = '\0'; } return -1; } while (0)
	if (m == NULL)
		CQ_TS_NO("not an open first i1Pro");
	if (nread < CQ_TSCAN_NMIN || nread > CQ_TSCAN_NMAX)
		CQ_TS_NO("reading count out of range");
	s = &m->ms[m->mmode];
	if (!s->reflective || !s->scan || s->emiss || s->trans || s->flash || m->uv_en)
		CQ_TS_NO("not in reflective strip mode");
	if (!s->cal_valid)
		CQ_TS_NO("not calibrated");
	if ((now - s->cfdate) > (WCALTOUT - CQ_TSCAN_CAL_SPARE_S))
		CQ_TS_NO("the calibration is about to expire");
	if (m->trig_thread != NULL && m->tr_t2 == 0)
		CQ_TS_NO("a trigger is still pending");
	if (!cq_ts1.set) {
		double it = s->inttime < m->min_int_time ? m->min_int_time : s->inttime, c;
		if (it > 1.01 * m->min_int_time)
			CQ_TS_NO("the integration time is not the strip mode's");
		if (cq_tscan_clock1(p, m, it) != I1PRO_OK) {
			m->c_inttime = 0.0;		/* the next ordinary reading sets its own mode */
			CQ_TS_NO("the clock mode could not be set");
		}
		c = floor(it / m->intclkp + 0.5);
		if (c < 1.0 || c > 65535.0)
			CQ_TS_NO("the integration time does not fit the clock");
		cq_ts1.intclocks = (int)c;
		cq_ts1.inttime = c * m->intclkp;
		c = floor(CQ_TSCAN1_LAMP_S / (m->subclkdiv * m->intclkp) + 0.5);
		if (c < 1.0 || c > 256.0)
			CQ_TS_NO("the lamp time does not fit the clock");
		cq_ts1.lampclocks = (int)c;
		cq_ts1.lamptime = c * m->subclkdiv * m->intclkp;
		cq_ts1.set = 1;
	}
#undef CQ_TS_NO
	if (int_ms != NULL)
		*int_ms = 1000.0 * cq_ts1.inttime;
	if (lamp_ms != NULL)
		*lamp_ms = 1000.0 * cq_ts1.lamptime;
	if (why != NULL && whylen > 0)
		why[0] = '\0';
	lampoff = i1pro2_cq_tscan_lampoff_ms_for_test > 0
	        ? i1pro2_cq_tscan_lampoff_ms_for_test : (int)CQ_LAMP_OFF_TIME;
	since = (int)(msec_time() - m->llamponoff);
	if (m->llamponoff != 0 && since < lampoff) {
		if (wait_ms != NULL)
			*wait_ms = lampoff - since;
		return 0;
	}
	return 1;
}

static i1pro_code cq_tscan_trigger1(i1pro *p, int lampclocks, int nmeas, int gain) {
	i1proimp *m = (i1proimp *)p->m;
	i1pro_code ev;
	int flags = (lampclocks > 0 ? 0 : I1PRO_MMF_NOLAMP) | (gain ? 0 : I1PRO_MMF_LOWGAIN);
	if ((ev = i1pro_setmeasparams(p, cq_ts1.intclocks, lampclocks, nmeas, flags)) != I1PRO_OK)
		return ev;
	m->c_intclocks = cq_ts1.intclocks;
	m->c_lampclocks = lampclocks;
	m->c_nummeas = nmeas;
	m->c_measmodeflags = flags;
	m->c_measmodeflags2 = 0;
	m->c_inttime = cq_ts1.inttime;
	m->c_lamptime = lampclocks * m->subclkdiv * m->intclkp;
	usb_reinit_cancel(&m->rd_sync);
	return i1pro_triggermeasure(p, TRIG_DELAY);
}

int i1pro_cq_tscan_fire(void *pp, int nread, int npatch, cq_tscan_rec *r) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_tscan_m1(pp);
	int nsb, gain;

	memset(r, 0, sizeof(*r));
	r->t_fire = msec_time();
	r->nread = nread;
	r->dark_ev = r->lit_ev = r->misc_ev = I1PRO_INT_NOTCALIBRATED;
	if (m == NULL || nread < CQ_TSCAN_NMIN || nread > CQ_TSCAN_NMAX || !cq_ts1.set)
		return -1;		/* nothing was sent */
	cq_ts1.set = 0;		/* the next pass sets its own */
	gain = m->ms[m->mmode].gainmode;
	nsb = m->nsen * 2;
	r->since_lamp_off_ms = r->t_fire - m->llamponoff;
	r->raw_dark = (unsigned char *)calloc(CQ_TSCAN_DARK_N, nsb);
	r->raw_lit = (unsigned char *)calloc(nread, nsb);

	/* ---- from here on: no return before the lit trigger was attempted ---- */
	if (r->raw_dark == NULL)
		r->dark_ev = I1PRO_INT_MALLOC;
	else if ((r->dark_ev = cq_tscan_trigger1(p, 0, CQ_TSCAN_DARK_N, gain)) == I1PRO_OK) {
		int rwbytes = 0, se;
		m->tr_t3 = msec_time();
		se = p->icom->usb_read(p->icom, &m->rd_sync, 0x82, r->raw_dark,
		                       CQ_TSCAN_DARK_N * nsb, &rwbytes, CQ_TSCAN_DARK_TOUT);
		m->tr_t7 = msec_time();
		m->l_inttime = m->c_inttime;
		if ((r->dark_ev = icoms2i1pro_err(se)) != I1PRO_OK && m->trig_rv != I1PRO_OK)
			r->dark_ev = m->trig_rv;
		else if (r->dark_ev == I1PRO_OK && rwbytes != CQ_TSCAN_DARK_N * nsb)
			r->dark_ev = I1PRO_HW_ME_SHORTREAD;
	}
	if (m->trig_thread != NULL) {
		m->trig_thread->del(m->trig_thread);	/* joins: its 0xC0 is out or failed */
		m->trig_thread = NULL;
		r->dark_sent = m->tr_t2 != 0 && m->trig_rv == I1PRO_OK;
	}
	r->t_dark_trig = m->tr_t1;
	r->t_dark_data = m->tr_t7;
	if (r->dark_ev == I1PRO_OK)
		r->raw_dark_len = CQ_TSCAN_DARK_N * nsb;

	m->tr_t1 = m->tr_t2 = m->tr_t7 = 0;
	if (r->raw_lit == NULL)
		r->lit_ev = I1PRO_INT_MALLOC;
	else if ((r->lit_ev = cq_tscan_trigger1(p, cq_ts1.lampclocks, nread, gain)) == I1PRO_OK)
		r->lit_ev = i1pro_readmeasurement(p, nread, 0, r->raw_lit, nread * nsb, NULL, i1p_norm);
	if (m->trig_thread != NULL) {
		m->trig_thread->del(m->trig_thread);
		m->trig_thread = NULL;
		r->lit_sent = m->tr_t2 != 0 && m->trig_rv == I1PRO_OK;
	}
	r->t_lit_trig = m->tr_t1;
	r->t_lit_data = m->tr_t7;
	/* ---- the lamp trigger has been attempted ---- */

	if (r->lit_ev == I1PRO_OK) {
		r->ngot = nread;
		r->raw_lit_len = nread * nsb;
	}
	r->misc_ev = i1pro_getmisc(p, &r->misc[0], &r->misc[1], &r->misc[2], &r->misc[3], &r->misc[4]);
	r->t_misc = msec_time();

	if (r->dark_ev != I1PRO_OK || r->lit_ev != I1PRO_OK)
		return 1;
	if (i1pro2_cq_tscan_noproc_for_test)
		return 0;
	return cq_tscan_process(p, r, cq_ts1.inttime, gain, npatch);
}
