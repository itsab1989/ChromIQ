/* ChromIQ's own (4.3.130), included at the end of i1pro_imp.c, never written by
 * scripts/vendor_instlib.py: the red at once after a REFUSED first pass of a
 * hand dual scan. OPT-IN: ChromIQ's helper calls it only with
 * --lights-red-at-once (Preferences > Beta, off by default; the owner,
 * 25 Dec 2026: "so that one tester can try it"). Nobody has recorded or tried
 * a red while the ruler stream of the first pass is open; only the BLUE has
 * been (21 of 21). The bytes are RED2 as recorded, through cq_lights_send.
 * No EEPROM access (ArgyllCMS's EEPROM writing is compiled out as well).
 * AGPL-3.0, as i1pro_imp.c. */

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
	cq_lights_send(p, CQ_LIGHTS_RED2, CQ_LIGHTS_TOUT);
	return m->cq_lights == CQ_LIGHTS_LIT && m->cq_lights_prog == CQ_LIGHTS_RED2 ? 1 : -1;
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
