"""Measurement sound feedback (#131, Phase 1).

A small, low-latency sound layer for the Measure tab. Short ``.wav`` clips are
played with ``QSoundEffect`` (pre-loaded into memory, so they fire at the exact
event with no disk-load delay — unlike ``QMediaPlayer``, which buffers).

Design (confirmed with Knut on #131):

* **Folder-driven choices.** Sounds live under a *sounds folder* with three
  sub-folders — ``measurement-events/``, ``slow-down/`` and ``task-complete/``.
  The choice list for each event is simply the ``.wav`` files present in its
  sub-folder (filename stem → list entry), always with ``OFF`` on top. ChromIQ
  ships a freely reusable default pack under ``assets/sounds/`` — synthesised by
  ``scripts/make_default_sounds.py`` except for the applause, which is a CC0
  recording (see ``assets/sounds/CREDITS.md``); the user can point
  Preferences → Paths at their own folder to extend or replace it.
* **Per-event selection** is stored in settings (``sound_choice_<event>``); a
  master ``sound_enabled`` switch (the Measure-tab checkbox) turns the whole
  layer on or off.
* **Only completion sounds may play outside a measurement.** During a
  measurement every event may sound; when no measurement is running only the two
  *task-complete* events (measurement finished, profile built) are allowed — the
  manager enforces this so a stray signal can never make noise at rest.

This module is Qt-dependent (``QSoundEffect``) but otherwise self-contained; the
UI wires signals to :meth:`SoundManager.play`.
"""
from __future__ import annotations

import logging
from pathlib import Path

from core.resource_path import resource_path

log = logging.getLogger(__name__)

OFF = "OFF"

# QtMultimedia is imported lazily and defensively: on a packaged build where the
# multimedia plugin somehow didn't ship (or on a Linux box with no audio server
# available at import time), the whole sound layer must degrade to a silent
# no-op — it must NEVER raise into the measurement or profile-build flow. The
# result is cached so we probe the import only once.
_QSOUND_EFFECT = ...          # ... = "not probed yet"; None = unavailable


def _sound_effect_cls():
    """The ``QSoundEffect`` class, or ``None`` when audio isn't available in
    this build/environment. Probed once, then cached.

    **The garbage collector is held off for the duration of the import**, and
    that is not a micro-optimisation. Importing QtMultimedia allocates enough to
    trip a collection, and if a Qt widget happens to be waiting to be collected
    at that moment, its C++ destructor re-enters Python — an event filter, a
    resize handler — while the interpreter is in the middle of building the new
    module. That crashed a test worker outright (segfault in ``sipQWidget::
    eventFilter`` under ``gc_collect_main``, #131, 2026-08-03), and it can
    happen in the app too: this probe runs when the user ticks the sound box,
    which is exactly the moment after a dialog they just closed is due for
    collection. The import is short, so nothing is lost by deferring the sweep.
    """
    global _QSOUND_EFFECT
    if _QSOUND_EFFECT is ...:
        import gc
        was_enabled = gc.isenabled()
        gc.disable()
        try:
            from PyQt6.QtMultimedia import QSoundEffect
            _QSOUND_EFFECT = QSoundEffect
        except Exception as exc:      # noqa: BLE001 — ImportError or plugin error
            log.warning("Measurement sounds disabled — QtMultimedia "
                        "unavailable: %s", exc)
            _QSOUND_EFFECT = None
        finally:
            if was_enabled:
                gc.enable()
    return _QSOUND_EFFECT


def audio_available() -> bool:
    """True when this build/environment can play sounds at all."""
    return _sound_effect_cls() is not None

# ---- event keys (also the settings-key suffixes) ---------------------------
PATCH_OK = "patch_ok"
PATCH_OUT_OF_TOL = "patch_out_of_tol"
STRIP_OK = "strip_ok"
STRIP_FAIL = "strip_fail"
INSTRUMENT_ERROR = "instrument_error"
#: 4.3.140: the first pass of an i1Pro 2 dual scan strip was read, the second is due
#: (measurement_window_sounds.md 4n, awaiting confirmation)
DUAL_PASS_ONE_OK = "dual_pass_one_ok"
SLOW_DOWN = "slow_down"
MEASUREMENT_FINISHED = "measurement_finished"
PROFILE_BUILT = "profile_built"

MEASUREMENT_EVENTS = [PATCH_OK, PATCH_OUT_OF_TOL, STRIP_OK, STRIP_FAIL,
                      INSTRUMENT_ERROR, DUAL_PASS_ONE_OK]
SLOW_DOWN_EVENTS = [SLOW_DOWN]
TASK_COMPLETE_EVENTS = [MEASUREMENT_FINISHED, PROFILE_BUILT]
ALL_EVENTS = MEASUREMENT_EVENTS + SLOW_DOWN_EVENTS + TASK_COMPLETE_EVENTS

#: events that are allowed to play when no measurement is running
OUTSIDE_MEASUREMENT_EVENTS = frozenset(TASK_COMPLETE_EVENTS)

#: which sub-folder an event's choices come from
SUBFOLDER_OF = {
    **{e: "measurement-events" for e in MEASUREMENT_EVENTS},
    **{e: "slow-down" for e in SLOW_DOWN_EVENTS},
    **{e: "task-complete" for e in TASK_COMPLETE_EVENTS},
}
SUBFOLDERS = ("measurement-events", "slow-down", "task-complete")

#: default sound (filename stem) for each event.
#:
#: Knut chose these after living with the pack through a real measurement
#: (#148, 2026-08-14): *"Patch reading looks off" to be set to "bump"*,
#: *"Measurement finished" to be set to "Chime-long"*, *"Profile build
#: finished" to be set to "applause"*. Anyone who has ever pressed Save in
#: Preferences carries a stored copy of the old choice, so schema 20 drops
#: those echoes — see AppSettings._migrate_sound_defaults.
DEFAULT_CHOICE = {
    PATCH_OK: "tick",
    PATCH_OUT_OF_TOL: "bump",
    STRIP_OK: "bell",
    STRIP_FAIL: "failure",
    INSTRUMENT_ERROR: "error",
    DUAL_PASS_ONE_OK: "one-more",
    SLOW_DOWN: "slowdown",
    MEASUREMENT_FINISHED: "chime-long",
    PROFILE_BUILT: "applause",
}

#: What each of those events defaulted to before Knut's choice, so a stored
#: value that is only an echo of the old default can be dropped and resolve to
#: the new one. A sound the user picked themselves is never touched.
SUPERSEDED_DEFAULT_CHOICE = {
    PATCH_OUT_OF_TOL: "thump",
    MEASUREMENT_FINISHED: "drumroll",
    PROFILE_BUILT: "trumpet",
}


def _setting_key(event: str) -> str:
    return f"sound_choice_{event}"


# ---- waking the audio device once, before it is needed (#148) --------------
#
# What the fault actually is, measured rather than assumed. Playing the same
# clip several times a second apart, only the FIRST was quiet:
#
#     *"the very first one was pretty quiet. then they became louder and better
#     to hear for me … the repetitions were the same to my ear."*
#
# So this is a COLD START, not a per-sound cost. Qt 6.10's QRtAudioEngine
# suspends the audio device when the last voice ends, but the hardware itself
# stays warm for a while afterwards — which is why a sound that follows another
# within a second or so is fine, and why the first sound after a silence loses
# its opening. During a measurement the per-patch cues come every half second or
# so and keep each other alive; the one that suffers is the first.
#
# The cure is therefore to make sure the first real sound is never the cold one:
# play a single inaudible clip in advance and let the real cue follow into an
# already-running device.
#
# **This clip ends.** That is the whole safety argument, and it is the
# difference between this and the version that had to be withdrawn. That one
# held a voice that never ended, which pinned one CoreAudio stream open for the
# life of the app; on an external USB device that stream could die with no way
# back and every later sound went into it — *"After your fix not a single sound
# is playing."* A warm-up that finishes is just an ordinary short sound. If it
# fails, or the device ignores it, the worst case is that nothing is gained —
# never that something is lost.

#: How long the inaudible warm-up clip runs. It must still be playing when the
#: real sound starts, so that the device is continuously busy across the join
#: and cannot doze again in between.
_WARMUP_SECONDS = 0.80

#: How long to wait after starting the warm-up before playing a sound the user
#: is meant to hear.
#:
#: Knut measured the window for us, and his arithmetic is the reason for this
#: number rather than a guess. With the shipped pack he found ``bump`` (140 ms)
#: only just audible — *"cut off closest to the sound's end, so a very small
#: tick is heard"* — while ``thump`` (120 ms), ``click`` (12 ms) and ``tick``
#: (8 ms) were silent altogether. So roughly 120-140 ms of every sound was
#: being swallowed, and he suggested a startup time "about the length of the
#: bump sound (maybe rounding up to a nice number)".
#:
#: 300 ms is that, doubled. The margin is deliberate: it is the same figure on
#: hardware we cannot test, the cost is a delay on a button whose only job is to
#: let you hear a sound, and being too short is indistinguishable from being
#: broken.
WARMUP_LEAD_MS = 300


def _warmup_file(rate: int, channels: int) -> "Path | None":
    """A tiny near-silent ``.wav`` at *rate*/*channels*, written once and cached
    in the temp directory. ``None`` if it cannot be written.

    Not digital silence: it carries a ±1 LSB dither (-90 dBFS, far below what
    any speaker can reproduce) so it travels the normal mixing path rather than
    a "this voice is muted" shortcut.
    """
    import tempfile
    path = (Path(tempfile.gettempdir())
            / f"chromiq_warmup_{rate}_{channels}.wav")
    try:
        if path.is_file() and path.stat().st_size > 44:
            return path
        import random
        import wave
        rnd = random.Random(0)                    # reproducible
        n = int(rate * _WARMUP_SECONDS) * channels
        data = bytearray()
        for _ in range(n):
            data += rnd.choice((-1, 0, 1)).to_bytes(2, "little", signed=True)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(data))
        return path
    except Exception as exc:      # noqa: BLE001 — never break a measurement
        log.debug("could not create the warm-up clip: %s", exc)
        return None


def formats_in_use(settings) -> set:
    """The distinct ``(sample_rate, channels)`` of every sound currently
    selected.

    Qt pools its audio engine per (device, format) and keeps each ``.wav``'s own
    rate and channel count, so a 44.1 kHz warm-up wakes only the 44.1 kHz
    engine. The bundled pack is uniformly 44.1 kHz mono, but a user's own file
    may be anything, so each format in use is warmed.
    """
    import wave
    out: set = set()
    for event in ALL_EVENTS:
        path = resolve_file(settings, event)
        if path is None:
            continue
        try:
            with wave.open(str(path)) as w:
                out.add((w.getframerate(), w.getnchannels()))
        except Exception:         # noqa: BLE001 — an unreadable/odd .wav
            continue
    return out


#: The warm-up clips, loaded once and kept. Loading matters: ``setSource`` is
#: asynchronous, so a freshly-built effect does not start playing the instant
#: ``play()`` is called — and a warm-up that starts late is a warm-up that does
#: not warm. These are only ever *played*, never left playing, so they hold the
#: audio engine exactly as the ordinary measurement effects already do.
_WARMUP_EFFECTS: dict = {}


def warm_up_enabled(settings) -> bool:
    """Whether to touch the audio device before playing a sound — **off unless
    the user asks for it** (#148).

    THIS DEFAULT IS THE WHOLE POINT, so it is worth saying why plainly.

    Twice now, a change made to improve the first sound has left the reporter's
    machine with **no sound at all**. First a permanent voice held to stop the
    device suspending; then this warm-up, an inaudible clip played to wake the
    device before the real one. Both are harmless here and on every machine we
    can test. Neither is harmless on his: an external audio device on a USB-C
    hub, where whatever ChromIQ does to the device first appears to take the
    real sound with it.

    Knut, 2026-08-14, on the beta carrying the warm-up: *"No sounds what so
    ever. And during measurement there was no sounds … you have messed up the
    sounds for all events, all messages, all measurements, button click on
    instrument, and all sounds in preferences sounds tab."* The version without
    it worked. The warm-up runs in exactly the two places he reports dead —
    arming a measurement, and every press of Play in Preferences — and it is the
    only audio change between the two versions.

    So the rule this default encodes: **a fix for a sound being quiet must never
    be able to make it silent.** Quiet is a nuisance; silent is a broken
    feature, and worse, one that reports nothing. Since the fault cannot be
    reproduced on any machine here, the safe shape is not a cleverer warm-up —
    it is to not touch the device at all by default, and let anyone who wants
    the louder first sound switch it on and judge for themselves.
    """
    try:
        return bool(settings.get("sound_warm_up_device", False))
    except Exception:      # noqa: BLE001 — a missing setting means "don't"
        return False


def warm_up_audio(settings) -> None:
    """Wake the audio device now, so the next real sound is not the cold one.

    Does nothing unless the user has switched it on — see :func:`warm_up_enabled`
    for why that is the default. Each clip plays once and finishes. Safe to call
    at any time, safe to call repeatedly, and safe when there is no audio at all.
    """
    if not warm_up_enabled(settings):
        log.debug("audio warm-up skipped (switched off)")
        return
    cls = _sound_effect_cls()
    if cls is None:                       # no audio in this build/environment
        return
    try:
        from PyQt6.QtCore import QUrl
        for fmt in formats_in_use(settings):
            eff = _WARMUP_EFFECTS.get(fmt)
            if eff is None:
                path = _warmup_file(*fmt)
                if path is None:
                    continue
                eff = cls()
                eff.setSource(QUrl.fromLocalFile(str(path)))
                eff.setVolume(0.02)
                _WARMUP_EFFECTS[fmt] = eff
            eff.play()
    except Exception as exc:      # noqa: BLE001 — a warm-up must never break a read
        log.debug("could not warm the audio device: %s", exc)


def preload_warm_up(settings) -> None:
    """Build the warm-up clips without playing them, so the first real warm-up
    starts instantly. Called when the sound layer is first armed.

    Skipped entirely when the warm-up is off, so that a user who never asked for
    it has no extra QSoundEffect objects against the audio device at all — the
    point of the default is that nothing touches the device, not merely that
    nothing is heard.
    """
    if not warm_up_enabled(settings):
        return
    cls = _sound_effect_cls()
    if cls is None:
        return
    try:
        from PyQt6.QtCore import QUrl
        for fmt in formats_in_use(settings):
            if fmt in _WARMUP_EFFECTS:
                continue
            path = _warmup_file(*fmt)
            if path is None:
                continue
            eff = cls()
            eff.setSource(QUrl.fromLocalFile(str(path)))
            eff.setVolume(0.02)
            _WARMUP_EFFECTS[fmt] = eff
    except Exception as exc:      # noqa: BLE001
        log.debug("could not prepare the warm-up clips: %s", exc)


# ---- why there is no "keep the audio device awake" here (#148) -------------
#
# Qt 6.10 rewrote QSoundEffect onto QRtAudioEngine, which suspends the audio
# device the moment the last voice finishes and resumes it for the next sound
# (qtmultimedia/src/multimedia/audio/qrtaudioengine.cpp). Every sound therefore
# pays a device start-up, and whatever is handed over while the hardware is
# still starting is lost — which is why the short cues went missing entirely.
#
# ChromIQ briefly countered that with an inaudible voice that never ended, so
# `m_voices` was never empty and the device was never suspended. It worked on
# an Apple Silicon Mac's built-in speakers, and was a disaster on the reporter's
# machine: *"After your fix not a single sound is playing. Not even those that
# previously played fine."*
#
# The reason is structural rather than a detail that could be patched. Qt's
# engine registry holds only weak references, so an engine — and its CoreAudio
# stream — lives exactly as long as some effect holds it. A permanent voice
# pins one stream open for the life of the app, and because `m_voices` is never
# empty the sink is never re-resumed either. On an external USB audio device,
# the kind that power-saves, drops out or renegotiates its sample rate, that
# single long-lived stream can die with no way back, and every later sound goes
# into it. A transient per-sound cost had been turned into a permanent
# dependency on one stream staying healthy, which is the worse bargain.
#
# So: not this way. Do not reintroduce a permanently-playing voice without
# testing on an external USB audio interface, not only built-in speakers.
#
# N2 (4.3.9) keeps the hardware running during a measurement in a DIFFERENT
# shape, core/audio_keepalive.py: its own QAudioSink per device, nothing else
# plays through it, only while a measurement is open, only with the warm-up
# switched on, never on Bluetooth or AirPlay. If it dies, only it dies. Still
# not tested on a USB audio device here: Knut's dock is the first one.


def bundled_sounds_root() -> Path:
    """The shipped default pack (``assets/sounds``)."""
    return resource_path("assets/sounds")


def sounds_root(settings) -> Path:
    """The active sounds folder: the user's Preferences → Paths folder when set
    and present, otherwise the bundled default pack."""
    custom = (settings.get("sound_folder", "") or "").strip()
    if custom:
        p = Path(custom).expanduser()
        if p.is_dir():
            return p
    return bundled_sounds_root()


def list_choices(settings, event: str) -> list[str]:
    """``["OFF", <stem>, …]`` for *event* — OFF plus every ``.wav`` in the
    event's sub-folder, case-insensitively sorted. Files from the bundled pack
    and the user's folder are merged, so a user folder adds to (rather than
    hides) the defaults."""
    stems: set[str] = set()
    sub = SUBFOLDER_OF[event]
    for root in {bundled_sounds_root(), sounds_root(settings)}:
        d = root / sub
        if d.is_dir():
            stems.update(p.stem for p in d.glob("*.wav"))
    return [OFF] + sorted(stems, key=str.lower)


def choice_for(settings, event: str) -> str:
    """The selected sound stem for *event* (or OFF). Falls back to the default
    when unset, and to OFF if the default file isn't available."""
    val = settings.get(_setting_key(event), None)
    if val is None:
        val = DEFAULT_CHOICE.get(event, OFF)
    if val == OFF:
        return OFF
    if val in list_choices(settings, event):
        return val
    return OFF


def file_for_stem(settings, event: str, stem: str) -> "Path | None":
    """The ``.wav`` for a specific *stem* in *event*'s sub-folder (or ``None``).
    Used to audition a not-yet-saved dropdown choice. Prefers the user's folder,
    then the bundled pack."""
    if not stem or stem == OFF:
        return None
    sub = SUBFOLDER_OF[event]
    for root in (sounds_root(settings), bundled_sounds_root()):
        cand = root / sub / f"{stem}.wav"
        if cand.is_file():
            return cand
    return None


def resolve_file(settings, event: str) -> "Path | None":
    """The ``.wav`` path for *event*'s current selection, or ``None`` (OFF /
    missing). Prefers the user's folder, then the bundled pack."""
    stem = choice_for(settings, event)
    if stem == OFF:
        return None
    sub = SUBFOLDER_OF[event]
    for root in (sounds_root(settings), bundled_sounds_root()):
        cand = root / sub / f"{stem}.wav"
        if cand.is_file():
            return cand
    return None


class SoundManager:
    """Pre-loads and plays the measurement sounds. One instance is shared by the
    Measure tab and the Build-Profile completion. Cheap to construct; it only
    touches audio when :meth:`arm` or :meth:`play` is called."""

    def __init__(self, settings) -> None:
        self._settings = settings
        self._effects: dict[str, object] = {}     # event -> QSoundEffect
        self._in_measurement = False
        #: Whether ChromIQ's own reading engine drives. On stock ArgyllCMS
        #: chartread our measurement sounds stay quiet. Knut's ruling (#131,
        #: 2026-07-27): "the ChromIQ sounds should not at all be wired or used
        #: for stock argyllcms chartread". On ChromIQ's engine both are heard:
        #: ArgyllCMS's own beeps (ready to slide; one after a good reading, two
        #: after a refused one) have played there again since 2026-08-15 (#148,
        #: Knut's option C), also with ChromIQ's sounds switched off.
        self._reading_engine = True
        #: N2: the stream that keeps the sound hardware running during a
        #: measurement (core.audio_keepalive), made on first use.
        self._keepalive = None

    # -- lifecycle ----------------------------------------------------------
    def enabled(self) -> bool:
        return bool(self._settings.get("sound_enabled", False))

    def arm(self, *, reading_engine: bool = True) -> None:
        """Pre-load every selected sound into memory before a measurement, so
        the first play of each isn't delayed by a disk read. A no-op (and a
        quiet one) when sounds are disabled.

        ``reading_engine`` says whether this measurement runs on ChromIQ's own
        engine. On stock ArgyllCMS chartread it is False and no measurement
        sound is played at all — see :attr:`_reading_engine`.
        """
        self._in_measurement = True
        self._reading_engine = bool(reading_engine)
        if not self.enabled():
            # Sounds switched off: nothing here touches the device at all.
            self.stop_keep_awake()
            return
        # N2 (Knut, 4.3.8-beta.3): with the warm-up on, the sound hardware is
        # kept running for the whole measurement, so neither the instrument's
        # ready beep (ArgyllCMS's own, played by macOS on the alert device,
        # R-202-1) nor a "Strip read OK" ten seconds after the last sound
        # starts into a stopped device.
        self._keep_awake()
        self._preload(ALL_EVENTS)
        # Pre-loading puts the SAMPLES in memory; it does nothing about the
        # DEVICE, which is asleep until something wakes it and swallows the
        # opening of whatever wakes it. Arming happens well before the first
        # patch is read, so waking it here means the first tick lands in a
        # running device — and the ticks that follow keep it awake themselves
        # (#148). One clip, played once.
        preload_warm_up(self._settings)
        warm_up_audio(self._settings)

    def disarm(self) -> None:
        """Leave measurement mode. Completion sounds may still play afterwards
        (they pre-load on demand)."""
        self._in_measurement = False
        self.stop_keep_awake()

    def _keep_awake(self) -> None:
        """Start :mod:`core.audio_keepalive` for this measurement, when the
        user has "Wake the audio device before playing a sound" on. Never when
        it is off: then nothing here touches the device (warm_up_enabled)."""
        if not warm_up_enabled(self._settings):
            self.stop_keep_awake()
            return
        try:
            if self._keepalive is None:
                from core.audio_keepalive import AudioKeepAlive
                self._keepalive = AudioKeepAlive()
                try:
                    from PyQt6.QtCore import QCoreApplication
                    app = QCoreApplication.instance()
                    if app is not None:
                        app.aboutToQuit.connect(self.stop_keep_awake)
                except Exception:      # noqa: BLE001
                    pass
            self._keepalive.start()
        except Exception as exc:      # noqa: BLE001 — never break a measurement
            log.debug("could not keep the audio device awake: %s", exc)

    def refresh_keep_awake(self) -> None:
        """Follow a changed "Wake the audio device" or sounds switch while a
        measurement is open (Preferences closed with OK): switched off, the
        stream stops at once, so "turn it straight back off" (the option's
        help text) works mid-measurement too; switched on, it starts. Outside
        a measurement nothing is started."""
        if self._in_measurement and self.enabled() \
                and warm_up_enabled(self._settings):
            self._keep_awake()
        else:
            self.stop_keep_awake()

    def stop_keep_awake(self) -> None:
        ka = getattr(self, "_keepalive", None)
        if ka is not None:
            ka.stop()

    @property
    def keeping_awake(self) -> bool:
        ka = getattr(self, "_keepalive", None)
        return bool(ka is not None and ka.running)

    def _preload(self, events) -> None:
        cls = _sound_effect_cls()
        if cls is None:                          # no audio in this build/env
            return
        from PyQt6.QtCore import QUrl
        QSoundEffect = cls
        for event in events:
            path = resolve_file(self._settings, event)
            if path is None:
                self._effects.pop(event, None)
                continue
            eff = self._effects.get(event)
            want = QUrl.fromLocalFile(str(path))
            if isinstance(eff, QSoundEffect) and eff.source() == want:
                continue                          # already loaded this file
            eff = QSoundEffect()
            eff.setSource(want)
            eff.setVolume(0.85)
            self._effects[event] = eff

    # -- playback -----------------------------------------------------------
    def play_window(self, event: str) -> None:
        """Sound a WINDOW ChromIQ is opening, whether or not a read is running.

        Knut, #130 2026-07-28: *"when starting a measurement without the
        colormunki connected, the window 'No instrument Found' comes, but
        without any sound."* The cue was in the right place and still silent —
        :meth:`play` drops anything that is not a completion sound once the
        measurement is over, and the instrument windows are raised **after** the
        process exits, by which time :meth:`disarm` has already run.

        A window is ChromIQ's own interface, not part of the reading, so the
        at-rest gate does not apply to it — the same reasoning that already
        exempts the completion sounds. ArgyllCMS does not beep for ChromIQ's
        windows either, so there is nothing to double here.

        Everything else still holds: the master switch, and a sound the user has
        set to "Off".
        """
        if not self.enabled():
            return
        try:
            eff = self._effects.get(event)
            if eff is None:
                self._preload([event])
                eff = self._effects.get(event)
            if eff is not None:
                eff.play()
        except Exception as exc:      # noqa: BLE001 — audio must never break a window
            log.debug("could not play window sound %s: %s", event, exc)

    def play_alarm(self, event: str, ignore_setting: bool = False) -> str:
        """4.3.52: the i1iO table's switch-off alarm (``ui.i1io_table_window``,
        ALARM_IGNORES_SOUND_SETTING). *ignore_setting* False: exactly :meth:`play_window`
        (the master switch and a sound set to Off hold, measurement_window_sounds.md W-3).
        True: the event's chosen sound, or the bundled default file when it is set to Off or
        missing, even with the master switch off. Returns what happened ("played",
        "sounds_off", "sound_set_to_off", "no_audio", "no_file"); never raises."""
        try:
            if not ignore_setting:
                if not self.enabled():
                    return "sounds_off"
                if choice_for(self._settings, event) == OFF:
                    return "sound_set_to_off"
                self.play_window(event)
                return "played"
            cls = _sound_effect_cls()
            if cls is None:
                return "no_audio"
            path = resolve_file(self._settings, event)
            if path is None:
                cand = bundled_sounds_root() / SUBFOLDER_OF[event] / \
                    f"{DEFAULT_CHOICE.get(event, '')}.wav"
                path = cand if cand.is_file() else None
            if path is None:
                return "no_file"
            from PyQt6.QtCore import QUrl
            key = "alarm:" + event
            eff = self._effects.get(key)
            want = QUrl.fromLocalFile(str(path))
            if not (isinstance(eff, cls) and eff.source() == want):
                eff = cls()
                eff.setSource(want)
                eff.setVolume(0.85)
                self._effects[key] = eff
            eff.play()
            return "played"
        except Exception as exc:      # noqa: BLE001 - audio must never break a page
            log.debug("could not play the alarm %s: %s", event, exc)
            return "error"

    def play(self, event: str) -> None:
        """Play *event*'s sound now, if sounds are on, a file is selected, and
        the event is allowed in the current context (only completion sounds play
        when no measurement is running). Safe to call from signal handlers.

        **Every decision here is logged, including the decisions to stay quiet.**
        Three rounds of #148 were spent guessing because the log could not answer
        the first question anybody asks — did ChromIQ try to play a sound, and if
        not, why not? A 36,000-line log of a completely silent session contained
        not one line from this module, because every log call sat on a failure
        path and nothing here fails: a suppressed sound is a normal return.

        The suppression rules are real and easy to mistake for a fault — sounds
        legitimately stop when no measurement is running, and legitimately stop
        when stock ArgyllCMS chartread is driving, because it beeps for itself.
        A user hearing nothing cannot tell those apart from a broken audio
        device, and neither could I. Now the log says which it was.
        """
        if not self.enabled():
            log.debug("sound %s not played: sounds are switched off", event)
            return
        if not self._in_measurement and event not in OUTSIDE_MEASUREMENT_EVENTS:
            log.debug("sound %s not played: no measurement is running", event)
            return
        # Stock ArgyllCMS chartread beeps for itself and cannot be silenced, so
        # ChromIQ stays quiet there rather than doubling every event (Knut,
        # #131 2026-07-27). Completion sounds belong to ChromIQ's own workflow,
        # not to the reading, so they are unaffected.
        if (self._in_measurement and not self._reading_engine
                and event not in OUTSIDE_MEASUREMENT_EVENTS):
            log.debug("sound %s not played: stock ArgyllCMS chartread is "
                      "driving and beeps for itself", event)
            return
        try:
            eff = self._effects.get(event)
            if eff is None:
                self._preload([event])
                eff = self._effects.get(event)
            if eff is None:
                log.warning("sound %s not played: no clip could be loaded "
                            "(choice=%s)", event, choice_for(self._settings, event))
                return
            eff.play()
            log.debug("sound %s played (choice=%s, source=%s)", event,
                      choice_for(self._settings, event), eff.source().toString())
        except Exception as exc:      # noqa: BLE001 — audio must never break a read
            log.warning("Sound play failed for %s: %s", event, exc)
