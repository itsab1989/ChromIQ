/* ChromIQ extensions to chartread (issue #126).
 *
 * Everything ChromIQ adds on top of stock chartread lives behind this
 * header + chromiq_json.c / chromiq_replay.c. Without --json / --replay on
 * the command line the fork behaves exactly like upstream chartread.
 *
 * Licensed AGPL-3.0 like chartread.c itself (see ../instlib/License.txt).
 */
#ifndef CHROMIQ_EXT_H
#define CHROMIQ_EXT_H

#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---- mode flags (set once during argument parsing) -------------------- */
extern int cq_json;      /* 1 = emit JSON events, accept JSON commands     */
extern int cq_autosave;  /* 1 = write .ti3 after every accepted strip      */
extern int cq_safenet;   /* 1 = misalignment safety net (opt-in, #50)      */
extern int cq_xychart;   /* 1 = engine handles XY/chart modes (else fall back) */
extern int cq_ruler;      /* --ruler: Preferences > Beta, the ruler check
                              (2026-11-14); see chromiq_chartread.c */
extern int cq_margin;     /* --margin-tolerance: Preferences > Beta, the
                              margin tolerance (2026-11-16, needs --ruler) */
extern int cq_i1pro2_lights; /* --i1pro2-lights: Preferences > Beta, the
                              i1Pro 2 indicator lights (2026-11-13) */

/* ---- the i1Pro 2 indicator lights (Beta, 2026-11-13) ---------------------
 * Without --i1pro2-lights nothing here runs and the driver's light code
 * (native/instlib/i1pro_imp.c, CHROMIQ PATCH) never sends anything.
 *
 * {"cmd":"lights_off_exit"} is how ChromIQ ends a session it would otherwise
 * kill (Discard and stop, declining to measure, quitting the app) while the
 * lights are in use: the lights go off, then the process ends itself exactly
 * as a kill ends it (SIGKILL; on Windows TerminateProcess with Qt's kill
 * code), writing nothing. The reader thread only sets cq_lights_off_pending
 * (CQ_LIGHTS_REQ_EXIT); the main thread, the one that drives the instrument,
 * carries it out at its next poll of the command queue (cq_cmd_take_key).
 * End of stdin asks for the same off (CQ_LIGHTS_REQ_OFF) without the kill:
 * the exit guard ends the process 1.5 s later as before. cq_lights_service is
 * NULL whenever the lights are not in use, and is cleared before the
 * instrument is closed. */
#define CQ_LIGHTS_REQ_OFF  1
#define CQ_LIGHTS_REQ_EXIT 2
extern volatile int cq_lights_off_pending;
extern void (*cq_lights_service)(void);
/* The choices inside the Beta option (2026-11-13; i1Pro 2 only):
 * --lights-signals: green / red after a reading and a pulsing white when
 * ready; --lights-during-reading: no off before a reading's own triggers.
 * Both 0 = 4.3.33. cq_lights_verdict (1 good, 2 bad) and _n are set by the
 * reader thread from {"cmd":"lights_result"}; cq_lights_poll is called by
 * the main thread where the instrument is idle (the armed wait for the next
 * strip or patch, the prompt and hold waits) and is NULL unless in use. */
extern int cq_lights_signals;
extern int cq_lights_left_on;
extern volatile int cq_lights_verdict;
extern volatile int cq_lights_verdict_n;
extern void (*cq_lights_poll)(void);
int cq_lights_take_verdict(int *n);
void cq_lights_drop_verdict(void);
extern volatile int cq_exiting_on_signal;   /* set by the signal handler */
void cq_end_process_like_a_kill(void);      /* never returns */
/* In the vendored driver (i1pro_imp.c); the same prototypes as i1pro_imp.h. */
int i1pro2_cq_lights_begin(void *pp);
void i1pro2_cq_lights_ready(void *pp);	/* the ready light, if in use and off */
int i1pro2_cq_lights_end(void *pp);
int i1pro2_cq_lights_choices(void *pp);
int i1pro2_cq_lights_firmware(void *pp);
extern void (*i1pro2_cq_lights_note)(int seq, int icom_err);
void i1pro2_cq_lights_options(void *pp, int signals, int left_on);
void i1pro2_cq_lights_owe(void *pp);
int i1pro2_cq_lights_owed_ms(void *pp);
void i1pro2_cq_lights_result(void *pp, int good);
extern void (*i1pro2_cq_lights_sent)(int seq);
extern void (*i1pro2_cq_lights_held)(int ms);	/* 4.3.37: a trigger waited for the quiet time */
extern void (*i1pro2_cq_lights_hold_poll)(void);	/* 4.3.37: asked during that wait */
extern int i1pro2_cq_lights_quiet_ms;	/* 4.3.52: the user's quiet time, ms; -1 = 2100 */
int i1pro2_cq_lights_second_pass(void *pp);	/* 4.3.52: the dual scan's blue; 1 = sent */
void i1pro2_cq_lights_ready_after_red(void *pp);	/* 4.3.149: the ready light once that red is over and the strip is waited for */
int i1pro2_cq_lights_first_pass_red(void *pp);	/* 4.3.130, opt-in: red after a refused first pass; 1 sent, 0 not, -1 failed */
void i1pro2_cq_lights_give_up(void *pp);	/* 4.3.130: no light request any more in this session */
extern int i1pro2_cq_lights_request_ms, i1pro2_cq_lights_data_ms;	/* 4.3.131: for the log; -1 = not begun */
extern const int i1pro2_cq_lights_quiet_default_ms;	/* 4.3.52: 2100, the driver's default */
extern const int i1pro2_cq_lights_blue_quiet_ms;	/* 4.3.52: the blue's own quiet time */
extern long i1pro2_cq_lights_blue_net;		/* 4.3.53: the last blue's ruler net count */
extern int i1pro2_cq_lights_blue_known;		/* 4.3.53: pass 1's direction known */
extern int i1pro2_cq_lights_held_after_blue;	/* 4.3.52: the last hold counted from the blue */
extern int i1pro2_cq_lights_blue_quiet_set_ms;	/* 4.3.53: the blue's wait from --lights-blue-quiet-ms; -1 = 370 */
extern int i1pro_cq_lamp_off_ms;	/* 4.3.53: ArgyllCMS's lamp wait from --lamp-off-ms; -1 = 1500 */
extern int i1pro2_cq_lamp_off_ms;	/* after 4.3.54: the i1Pro 2's own, --lamp-off-ms-i1pro2; -1 = see i1pro_imp.c */
int i1pro2_cq_wl_report(void *pp, char *buf, int len);	/* 4.3.59: the wavelength offset the filters use; reads only */
int i1pro_cq_first_report(void *pp, char *buf, int len);	/* 4.3.122: a first i1Pro's revision and calibration standard; reads only */
int i1pro2_cq_wl_nm(void *pp, double *nm);	/* 2026-11-29: the same offset in nm, for the kept dual tile; reads only */
void cq_lights_take_pending(void);	/* carries out a pending lights off / exit */
/* ...and the i1Pro 3's (i1pro3_imp.c), the same prototypes as i1pro3_imp.h. */
int i1pro3_cq_lights_begin(void *pp);
int i1pro3_cq_lights_end(void *pp);
extern void (*i1pro3_cq_lights_note)(int seq, int icom_err);
void i1pro3_cq_lights_options(void *pp, int signals, int left_on);
void i1pro3_cq_lights_owe(void *pp);
int i1pro3_cq_lights_owed_ms(void *pp);
void i1pro3_cq_lights_result(void *pp, int good);
int i1pro3_cq_lights_choices(void *pp);
int i1pro3_cq_lights_firmware(void *pp);
extern void (*i1pro3_cq_lights_sent)(int seq);

/* ---- the ruler check (Beta, 2026-11-14): the drivers' entries ---------- */
int i1pro2_cq_ruler_options(void *pp, int on);
void i1pro2_cq_ruler_arm(void *pp, int on);
int i1pro2_cq_ruler_state(void *pp);
int i1pro2_cq_ruler_firmware(void *pp);
int i1pro2_cq_ruler_take(void *pp, void *out);
int i1pro2_cq_tol_options(void *pp, int on);	/* the margin tolerance (Beta) */
int i1pro2_cq_trigger_wait_ms(void *pp);	/* 2026-11-16, for the ruler file */
int i1pro3_cq_ruler_options(void *pp, int on);
void i1pro3_cq_ruler_arm(void *pp, int on);
int i1pro3_cq_ruler_state(void *pp);
int i1pro3_cq_ruler_firmware(void *pp);
int i1pro3_cq_ruler_sensor(void *pp);
int i1pro3_cq_ruler_take(void *pp, void *out);
/* Replay: CHROMIQ_REPLAY_INSTRUMENT=i1pro2|i1pro3 (2 / 3, else 0), and the
 * record a {"cmd":"swipe","ruler":"<mode>"} asked for (1 = one). */
int cq_replay_ruler_gen(void);
int cq_replay_ruler_take(void *out);
int cq_replay_margin_ok(void);	/* the replay can hand over candidates */
/* "X-Rite i1Pro 3: keep M0, M1 and M2" (Beta): the replay's conditions record */
int cq_replay_cond_ready(void);
int cq_replay_cond_take(int cond, void *out, int n);	/* ipatch *out */
/* The i1Pro 2 dual scan (step 1, 2026-11-18): the replay's raw record of the
 * last reading (chromiq_replay.c, LAMP / UV lines and a DUALCAL block) */
#include "chromiq_dualscan.h"
int cq_replay_dual_ready(void);
int cq_replay_not_lined_up(void);	/* 2026-12-28: {"cmd":"swipe","fault":"not_lined_up"}, once */
int cq_replay_dual_take(int n, const cq_dual_cal **cal, const double **lamp,
                        const double **uv);
void cq_replay_spec_to_patch(const double *refl01, int nb, void *v);	/* ipatch *v */

/* ---- JSON event emission (no-ops when cq_json == 0) ------------------- */
void cq_emit_raw(const char *fmt, ...);   /* fmt is a complete JSON object */

/* #202: ONE JSON LINE IS WRITTEN WHOLE, WHICHEVER THREAD WRITES IT.
 * The scan_ready event comes from the instrument driver's helper thread
 * (inst.c delayed_scan_ready) while the main thread may be in the middle of a
 * multi-call event such as strip_read. Every JSON writer holds stdout's own
 * stdio lock for the whole line: it is recursive, and it is the very lock each
 * printf takes, so nothing can land inside a line. */
#ifdef NT
# define cq_out_lock()   _lock_file(stdout)
# define cq_out_unlock() _unlock_file(stdout)
#else
# define cq_out_lock()   flockfile(stdout)
# define cq_out_unlock() funlockfile(stdout)
#endif
void cq_emit_simple(const char *event);   /* {"event":"..."} */
void cq_emit_error(const char *kind, const char *detail);
void cq_json_escape(char *dst, size_t dstlen, const char *src);
/* A STALENESS MARKER FOR THE COMMITTED BINARY.
 *
 * ChromIQ.spec bundles native/chromiq-chartread — a build product committed to
 * the repository — while the engine prefers the CMake build tree. So a stale
 * bundled copy is invisible in a checkout: everything a developer runs uses the
 * fresh binary, and only the packaged app gets the old one.
 *
 * tests/test_cr30_packaging.py greps the committed binary for this string.
 * It used to grep for "CR30", which every build since the branch started
 * contains — so it stayed green over a binary that was months out of date.
 *
 * ⚠ BUMP THIS IN THE SAME COMMIT AS ANY CHANGE TO THE HELPER, and rebuild and
 * commit native/chromiq-chartread. The test tells you the expected value. */
#define CQ_HELPER_BUILD "chromiq-chartread 2027-01-02b legacy-labels+calibrate-on-request+file-as+atomic-autosave+button-retry+file-as-keeps-earlier+hold-after+hold-here+hold-here-patch+button-gestures+exit-guard+save-after-close+i1pro2-lights+i1pro3-lights+i1pro3-lights-choices+ruler-check+usb-step-detail+i1pro2-beta-paused+i1pro2-lights-quiet+resume-spectral-check+hold-interruptible+i1pro2-ruler-back+own-row-direction+turn-round+filter-event+i1pro3-conditions+conditions-commit-last+margin-tolerance+ruler-trigger-wait+margin-one-way+margin-accounted+i1io-table-scan+i1io-press-wait+i1pro2-dual-conditions+i1pro2-dual-resume-rule+i1pro2-dual-device+i1pro2-dual-safety+i1io-table-dual+i1io-table-dual-fix2+i1io-table-dual-calreset+i1pro2-dual-gaps+conditions-kept+lights-quiet+i1pro2-dual-blue+blue-own-quiet+blue-quiet-return-only+instrument-waits+blue-side+i1pro2-dual-fresh-start+uv-whole-middle+i1pro2-dual-pace+uv-window-gate+lamp-off-i1pro2+uv-aligned+uv-fallback-window+lamp-refused-no-blue+dual-startup-wavelength+wavelength-report+dual-tile-restore+spot-session+dual-stop-waits-for-press+dual-tile-wavelength+goto-whole-name+dual-cal-reason-strip+dual-table-rule-log+tdual-rule-log+dual-ka-zero-band+dual-pace-zeroed+dual-pass-windows+dual-uv-read-failed+dual-window-harm+dual-window-min-inner+dual-inner-bounds+first-i1pro-table+first-i1pro-rows+dual-two-readings+wrong-strip-switch+dual-harm-15+expected-d65+red-at-once+red-short+i1pro2-dual-ready-light+dual-ruler-log+condition-values+dual-not-lined-up+dual-pass-one-check+dual-trace+strip-light+dual-pass-one-ruler"
const char *cq_helper_build_string(void);


/* ---- command channel ---------------------------------------------------
 * A background thread reads stdin lines; commands are mapped to the same
 * key codes chartread's console path uses, and handed to the instrument
 * ui-callback poll exactly where console keys are handed over today.
 * cq_take_goto() additionally reports a pending goto target (strip label),
 * valid when the last taken key was CQ_KEY_GOTO. */
#define CQ_KEY_NONE  0
#define CQ_KEY_GOTO  1000  /* internal pseudo-key for {"cmd":"goto"} */
/* {"cmd":"file_as","strip":"C","as":"B"} (strip mode, Knut #182 6102031563):
 * the reading the engine filed under strip C was strip B. The strip loop
 * moves C's values to B, leaves C unread and puts the reader on C. */
#define CQ_KEY_FILE_AS 1001
const char *cq_take_file_as(void); /* "as" label for CQ_KEY_FILE_AS; the
                                      "strip" label is cq_take_goto()'s */
/* {"cmd":"turn","strip":"C"} (R2, 4.3.39): the person's answer "Turn this
 * strip round" to M-STRIP-REVERSED. The strip loop reverses the order of the
 * readings filed under strip C (spectra included, in the saved .ti3 too),
 * answers strip_turned with C's patches, and stays where it was. Only where
 * the strip loop registered 'u' as a command; anywhere else it is dropped.
 * The strip label travels as cq_take_goto()'s. Nothing is sent to the
 * instrument. */
#define CQ_KEY_TURN 1010
int cq_take_file_as_keep(void);    /* nz: "earlier":"keep" -- the strip the
                                      reading came off gets back the reading
                                      it had before that swipe (2026-10-21) */
void  cq_cmd_start(void);          /* start the stdin command thread */
int   cq_cmd_take_key(void);       /* CQ_KEY_NONE if no command pending */
const char *cq_take_goto(void);    /* target strip label for CQ_KEY_GOTO */

/* Blocking prompt read: in JSON mode polls the command queue (console is
 * never touched — stdin belongs to the command channel); otherwise falls
 * back to the console like stock chartread. */
int cq_wait_char(void);

/* #159: block for one line on the external-values (-x) channel. Fed by
 * {"cmd":"value","xyz":"X Y Z"} and by every key command, mirrored as a
 * one-character line. Needed because in JSON mode stdin belongs to the command
 * reader, so -x's own con_fgets can never succeed. */
int cq_wait_line(char *buf, int size);
int cq_line_overflow_count(void);  /* lines refused: queue full (protocol abuse) */

/* ---- a calibration the user asks for during a measurement -------------
 * {"cmd":"calibrate"} raises a flag of its own (never the key slot, never
 * the -x line queue). cq_uicallback turns it into a 'k' command only at
 * inst_armed and only while the strip or patch loop holds the gate open, so
 * it is acted on while the reader waits for the next strip or patch and
 * nowhere else -- not in a prompt, not in the whole-sheet (XY) loop.
 * {"cmd":"cal_cancel"} is honoured only inside that calibration. */
void cq_cal_gate_set(int on);
int  cq_cal_take_request(void);          /* gated */
int  cq_cal_take_request_ungated(void);  /* the "calibration damaged" wait */
void cq_cal_request_scope(int on);
int  cq_cal_take_cancel(void);
int  cq_poll_char(void);                 /* non-blocking key, or CQ_KEY_NONE */
void cq_sleep_poll(void);                /* the 20 ms poll interval */

/* ---- the instrument's button as Retry (B1, Basti 2026-10-21) ----------
 * The strip loop opens this gate only around its wait at the misread
 * prompt. cq_event_callback turns an inst_event_switch into
 * {"event":"switch"} only while it is open; every other prompt (Wrong Strip,
 * calibration, the menu) never sees a press reported. The misread error
 * event carries "button_retry":true when the connected instrument's driver
 * reports presses outside a scan (i1Pro, i1Pro 2, i1Pro 3, ColorMunki). */
void cq_switch_gate_set(int on);
int  cq_switch_gate_open(void);
/* Replay only: {"cmd":"switch"} -- a press of the fake instrument's button. */
void cq_replay_switch_press(void);

/* ---- groups of presses of the instrument's button ----------------------
 * (Basti 2026-10-25, after jctay's forum post 149841.) OFF unless the GUI
 * starts the engine with --gestures <ms>:<counts>; without it every line in
 * this block is inert and the engine behaves byte for byte as before.
 *
 * With it, and only for an instrument whose driver reports presses outside a
 * scan (cq_button_retry_ok: the i1Pro line and the ColorMunki), every press
 * the driver reports while the engine LISTENS is timed: from the moment a
 * waiting strip or patch is triggered until its reading is decided, and while
 * the switch gate is open (the misread prompt and the holds). Presses whose
 * gaps are each at most <ms> form one group. A group of 2 or 3 presses whose
 * count is in <counts> ("23" = both) is a gesture; anything else counts as a
 * single press, i.e. exactly what one press does today, only after <ms> of
 * quiet. See the strip and patch loops for where a gesture can be made and
 * why a reading can never become one. */
extern int cq_gesture_ms;       /* 0 = off: the wait for a further press */
extern int cq_gesture_counts;   /* bit n set: an n-press group has an action */
extern int cq_button_test;      /* --button-test: Preferences' "Try it" */
void   cq_gesture_activate(int on);  /* this session's instrument can do it */
int    cq_gesture_active(void);
double cq_now_ms(void);              /* a monotonic clock, in ms */
void   cq_press_reset(void);         /* forget every press noted so far */
void   cq_press_listen(int on);      /* note presses outside the gate too */
void   cq_press_note_trigger(void);  /* a waiting strip or patch was triggered */
double cq_press_trigger_age_ms(void); /* ms since that trigger, -1 if none */
/* From the event callback: 1 when the press was taken here (gestures on). */
int    cq_press_from_driver(void);
/* Block until the group that began with the trigger is complete; returns its
 * size (0: no trigger was noted) and fills gaps_ms[0..size-2]. Presses after
 * a gap longer than the wait belong to no group and are dropped. */
int    cq_press_wait_group(int *gaps_ms, int maxgaps);
/* 1 when a group of *n* presses is a gesture (2 or 3, and in --gestures). */
int    cq_gesture_counts_for(int n);
/* Format ,"presses":n,"gaps_ms":[..] into buf (for the events). */
void   cq_press_group_json(char *buf, size_t len, int n, const int *gaps_ms);
/* The gate's own grouping, called from every wait that has the gate open: a
 * complete group is reported as {"event":"switch"} (a single press, as
 * today) or {"event":"gesture",...,"where":"<where>"}. */
void   cq_press_group_poll(const char *where);
/* Replay only: {"cmd":"presses","at_ms":"0,300,650"}, a person pressing the
 * button at those times: a press at a waiting strip starts a scan that ends
 * "Reading is too short" 220 ms later, as a quick tap does on a ColorMunki. */
void   cq_replay_presses(const char *at_ms);
/* stdin has closed: nothing more will ever be asked (--button-test). */
extern volatile int cq_stdin_eof;

/* ---- the instrument is always let go (hand test, 2026-10-25) ------------
 * Basti's ColorMunki: after quit, Ctrl+C or its stdin closing, the engine
 * stayed alive and kept the instrument ("Device being used?") until SIGTERM.
 * Closing an instrument can block for ever in the driver (a switch thread
 * that never ends, a USB close inside the signal handler), and the ONLY
 * thing that frees a USB device for certain is the process ending. So, in
 * JSON mode, a watchdog thread ends the process with _exit() once a deadline
 * has passed: armed when stdin closes (nobody can ever ask again), when the
 * instrument is being closed (it->del, whatever path the engine ends by),
 * and on SIGINT / SIGTERM / SIGHUP. A clean ending is always quicker than
 * the deadline, so it changes nothing there. */
#define CQ_EXIT_GRACE_MS 1500
/* Once the instrument's close has RETURNED, the process has this long to
 * finish (the final .ti3 is written after the close): the close's own 1.5 s
 * must never cut that write short. */
#define CQ_EXIT_AFTER_CLOSE_MS 30000
void cq_exit_close_begin(void);           /* it->del starts: 1.5 s */
void cq_exit_close_end(void);             /* it->del returned: 30 s */
void cq_exit_deadline_arm(int ms);        /* never moves an earlier deadline */
void cq_exit_guard_start(void);           /* the watchdog thread */
void cq_exit_guard_signals(void);         /* our handlers, chained to the old */

/* ---- the pause between pages (jctay 149802, Basti 2026-10-23) ----------
 * {"cmd":"hold_after","strip":"F"}: once strip F has been read and accepted
 * (every question the engine asks about it answered), the strip loop does not
 * arm the next strip. It reports {"event":"held","strip":"F","button":b} and
 * waits, with the switch gate open, so a press of the instrument's button is
 * reported as {"event":"switch"} and can never start a scan. The GUI decides
 * which strips to hold after; every strip_ready forgets the request, so it
 * applies only to the strip it was sent for.
 *
 * In the hold: {"cmd":"resume"} goes on as the engine would have (next
 * unread); forward, back, next_unread and goto move from the strip just
 * read; any other command (done, quit, file_as, a calibration request) ends
 * the hold and is left waiting for the strip menu, which acts on it as
 * always. */
#define CQ_KEY_RESUME 1002   /* {"cmd":"resume"}: meaningful only in the hold */
#define CQ_HOLD_OTHER 1003   /* cq_hold_wait: a command is left for the menu */
/* {"cmd":"hold"} (agent 30, 2026-10-23): hold HERE, at the strip menu the
 * engine is waiting at, without reading anything. Sent by the GUI while a
 * window that finishes the measurement ("All Strips Read") is open, so a
 * press of the instrument's button cannot start a reading that would replace
 * a good strip behind that window. The hold is the one above (the switch gate
 * open, a press only reported); resume offers the SAME strip again, the moves
 * move from it, anything else is left for the menu. Taken only while a strip
 * is armed (inst_armed); anywhere else it is dropped, never a trigger.
 * Patch by patch the same, at the patch menu (agent 33, 2026-10-23). */
#define CQ_KEY_HOLD   1004
void cq_hold_clear(void);
int  cq_hold_matches(const char *strip);
/* Block in the hold. Returns CQ_KEY_RESUME, 'f', 'b', 'n', CQ_KEY_GOTO (its
 * label copied into *label*) or CQ_HOLD_OTHER. */
int  cq_hold_wait(char *label, size_t labellen);

/* Outcome of one requested calibration (cq_run_requested_calibration). */
#define CQ_CALREQ_DONE        0
#define CQ_CALREQ_CANCELLED   1
#define CQ_CALREQ_FAILED      2
#define CQ_CALREQ_UNAVAILABLE 3

/* ---- replay instrument -------------------------------------------------
 * cq_replay_path != NULL enables replay mode: no USB, readings come from a
 * replay script (see chromiq_replay.c header comment for the format). */
extern const char *cq_replay_path;
int  cq_replay_active(void);
int  cq_replay_load(const char *path);
/* Arm the replay's spot instrument with the current patch's expected XYZ,
 * so a headless patch-by-patch read echoes it back (measured == expected).
 * No-op unless replay mode is active. */
void cq_replay_arm_spot(const double xyz[3]);
#ifdef CQ_REPLAY_DUAL_SPOTS
void cq_replay_arm_spot_at(const char *loc);	/* the test build's dual patches by location */
#endif
void cq_replay_arm_spot_n(int n);	/* the spot session (item 43): press n */

/* Pending swipe injected by the command channel ({"cmd":"swipe", ...}) */
extern volatile int cq_swipe_pending;
extern char cq_swipe_as[8];
extern int  cq_swipe_reversed;
extern char cq_swipe_fault[16];
/* 2026-12-28: {"cmd":"keep_m0"}, read (and cleared) at the misread prompt only */
extern volatile int cq_keep_m0_asked;
/* 2026-12-31: {"cmd":"dual_pass_one_wrong"}, cleared when pass 2 is asked for */
extern volatile int cq_dd_first_wrong;
/* replay only: the swipe's "pass" field; cq_replay_pass_one() takes it */
extern char cq_swipe_pass[8];
int cq_replay_pass_one(void);
extern char cq_swipe_reason[96];   /* B1: a misread's driver sentence */
extern char cq_swipe_ruler[16];    /* the ruler check: the fake ruler's mode */
extern char cq_swipe_margin[16];   /* the margin tolerance: the fake segments */

/* #202: a pending instrument trigger injected by {"cmd":"trigger"} (replay
 * only). The replay instrument then does what the i1Pro driver does when its
 * button is pressed: reports inst_triggered (scan_started), and raises the
 * ready-to-scan moment after `cq_trigger_ready_ms` through Argyll's own
 * issue_scan_ready(). Default 700 ms = the i1Pro's 200 ms + 0.5 s lamp time
 * (i1pro_imp.c:3197). */
extern volatile int cq_trigger_pending;
extern int cq_trigger_ready_ms;

/* Declarations that need Argyll's inst types — visible only to translation
 * units that include inst.h first. */
/* The i1iO 2 table scan (study, 2026-11-16; chromiq_tablescan.c): set ONLY
 * while --i1io-table-scan runs; the command thread hands it every "tscan_*"
 * command. NULL (always, without the switch): such commands are ignored. */
extern void (*cq_tscan_line_hook)(const char *line);
/* The i1iO 2 table drive's button wait (round B, chromiq_presswait.c): set ONLY
 * while --i1io-press-wait runs; the command thread hands it every "press_*"
 * command. NULL (always, without the switch): such commands are ignored. */
extern void (*cq_presswait_line_hook)(const char *line);
/* The i1Pro 2 dual scan (step 2, chromiq_dualdev.c): called after every
 * successful calibration (chromiq_cal.c) while a real i1Pro 2 dual session
 * runs; NULL otherwise. Its argument is the inst. */
extern void (*cq_cal_done_hook)(void *it);

/* The i1Pro 2 dual scan on the i1iO 2 table (2026-11-18): --i1io-table-dual,
 * only with --i1io-table-scan (chromiq_tablescan.c). 0 without the switch:
 * nothing of the dual row is reachable. */
extern int cq_tscan_dual;

#ifdef INST_H
int cq_run_table_scan(int comport, flow_control fc, const char *outdir,
	void (*guard)(inst *it));
int cq_run_press_wait(int comport, flow_control fc, void (*guard)(inst *it));
inst *cq_new_replay_inst(a1log *log,
	inst_code (*uicallback)(void *cntx, inst_ui_purp purp), void *cntx);
/* JSON-mode replacement for instappsup's inst_handle_calibrate(): same
 * state machine, but prompts become cal_* events and answers arrive as
 * commands. Never reads the console. */
/* 4.3.59: one {"event":"wavelength","when":...} for an i1Pro 2: which wavelength
 * offset its filters use and where it came from (a calibration in this process, the
 * restored calibration file, or the factory filters). Reads the driver's state only:
 * nothing is sent to the instrument. Prints nothing for any other instrument. */
void cq_emit_wavelength(inst *it, const char *when);
void cq_emit_first_i1pro(inst *it);	/* 4.3.122: a first i1Pro's revision, for the log; sends nothing */
inst_code cq_handle_calibrate(inst *p, inst_cal_type calt, inst_cal_cond calc,
	int doimmediately);
/* A calibration the user asked for: inst_calt_available, with prompts that
 * carry "requested":true and a Cancel (cal_cancel) that keeps the session.
 * Emits no terminal event itself -- the caller emits one cal_result. Fills
 * *prompted (a placement prompt was shown) and detail (the failure). */
int cq_run_requested_calibration(inst *p, int *prompted, char *detail,
	size_t detail_len);
/* The JSON-mode uicallback: identical classification to instappsup's
 * def_uicallback, with the command queue as the key source. */
inst_code cq_uicallback(void *cntx, inst_ui_purp purp);
/* #202: JSON-mode instrument event callback. On inst_event_scan_ready it plays
 * the beep the driver plays when no callback is registered, then emits
 * {"event":"scan_ready"}. Runs on Argyll's helper thread. */
void cq_event_callback(void *cntx, inst_event_type event);
#endif /* INST_H */

#ifdef __cplusplus
}
#endif
#endif /* CHROMIQ_EXT_H */
