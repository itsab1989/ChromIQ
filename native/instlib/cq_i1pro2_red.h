/* ChromIQ's own (4.3.130, rebuilt for 4.3.131), included at the end of
 * i1pro_imp.c, never written by scripts/vendor_instlib.py: the red at once
 * after a REFUSED first pass of a hand dual scan. OPT-IN: ChromIQ's helper
 * calls it only with --lights-red-at-once (Preferences > Beta, off by default).
 *
 * 4.3.130 sent RED2 here, 2990 bytes, with CQ_LIGHTS_TOUT (0.25 s). On a real
 * i1Pro 2 (firmware 634, Windows) that write timed out 3 of 3 times. While the
 * ruler stream is open an i1Pro 2 took light writes at 5.65 to 5.76 ms per
 * 64-byte packet (21 of 21 recorded blues; 1.95 to 1.99 with it closed), so
 * RED2 needs about 265 to 271 ms there: the limit was most likely shorter than
 * the write. NOT PROVEN: an instrument that takes nothing looks the same.
 *
 * Since 4.3.131 the SHORT RED: the first 702 bytes of the recorded RED2 (its
 * red block, played twice, then the program ends and the light is dark) with
 * the block count 2 set to 1. It is as long as the BLUE, which is taken over
 * the open stream, and its block is the BLUE's with another LED mask. Every
 * byte but the count is as recorded, and one-block programs that end by
 * themselves were recorded too (OFF_SLOW); but THIS program was never sent to
 * a real instrument. No new request and no EEPROM access (ArgyllCMS's EEPROM
 * writing is compiled out as well). AGPL-3.0, as i1pro_imp.c. */

#define CQ_RED2_SHORT_BYTES 702		/* 4 (block count) + 4 + 694 (the red block) */
/* s, for the request and again for the bytes: about 8 times the 63 ms the
 * BLUE's 702 bytes take there; at worst 1 s in all, the time the app waits before
 * it ends the helper by force: do not raise it. A press or a Stop during the
 * write is kept and taken after it. */
#define CQ_RED2_SHORT_TOUT 0.5

static const unsigned char *cq_lights_red2_short(int *size) {
	static unsigned char seq[CQ_RED2_SHORT_BYTES];
	memcpy(seq, cq_lights_seq_red2, sizeof(seq));
	seq[3] = 1;				/* one block instead of two */
	*size = (int)sizeof(seq);
	return seq;
}

/* The short red was the last light and the ruler stream it went over still
 * runs. It ends dark by itself 1.3 s after it began, so no "off" is written
 * over the open stream for it. After the stream is closed the driver treats it
 * as any light (cq_lights LIT: dark before a calibration, off at the close),
 * because nobody has seen yet that it really ends dark. */
static int cq_lights_red_over_stream(i1proimp *m) {
	cq_ruler_ctx *c = (cq_ruler_ctx *)m->cq_ruler_ctx;
	return m->cq_lights == CQ_LIGHTS_LIT && m->cq_lights_prog == CQ_LIGHTS_RED2_SHORT
	    && c != NULL && !c->done;
}

/* Sent only when everything i1pro2_cq_lights_second_pass asks for holds: the
 * lights are in use with result signals, inside the wait of the return pass
 * with its stream running, no trigger pending, the button not pressed yet.
 * 1 = it went out, 0 = not sent, -1 = the write failed (the lights are then
 * given up for the session, as after any failed light request). */
int i1pro2_cq_lights_first_pass_red(void *pp) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_lights_m(p);
	if (m == NULL || !m->cq_lights_signals || !m->cq_lights_reading
	 || cq_lights_trigger_pending(m) || cq_lights_pressed(m)
	 || i1pro2_cq_dual_phase(pp) != CQ_DUAL_PHASE_UV
	 || !i1pro2_cq_dual_uv_pass_ready(pp))
		return 0;
	cq_lights_send(p, CQ_LIGHTS_RED2_SHORT, CQ_RED2_SHORT_TOUT);
	return m->cq_lights == CQ_LIGHTS_LIT && m->cq_lights_prog == CQ_LIGHTS_RED2_SHORT ? 1 : -1;
}

/* The ready light after the short red (4.3.149, issue 228). RED2, the red every
 * other refusal gets, goes on into PULSE's soft white by itself; the short red
 * ends dark, so the strip waited for next showed no light at all. Called by the
 * helper where it has just asked for a strip and waits (cq_lights_prompt),
 * where PULSE also stands after a calibration between two strips: nothing
 * unless the short red is the last light sent, its ruler stream is closed, no
 * reading is under way and no trigger is pending. PULSE as after a calibration,
 * the same bytes and limit; the next trigger then waits the ordinary quiet time
 * (RULE B). Once: the last light is PULSE afterwards. */
void i1pro2_cq_lights_ready_after_red(void *pp) {
	i1pro *p = (i1pro *)pp;
	i1proimp *m = cq_lights_m(p);
	if (m == NULL || !m->cq_lights_signals || m->cq_lights != CQ_LIGHTS_LIT
	 || m->cq_lights_prog != CQ_LIGHTS_RED2_SHORT || m->cq_lights_reading
	 || cq_lights_trigger_pending(m) || cq_lights_red_over_stream(m))
		return;
	cq_lights_send(p, cq_lights_ready_prog(m), CQ_LIGHTS_TOUT);
}

/* No light request any more in this session, not even an off: the ruler
 * stream may still be open. Sends nothing. */
void i1pro2_cq_lights_give_up(void *pp) {
	i1proimp *m = cq_lights_m((i1pro *)pp);
	if (m == NULL)
		return;
	m->cq_lights = CQ_LIGHTS_DONE;
	m->cq_lights_owed = 0;
}
