"""scripts/backup_ranking.py (2026-12-07): la medición diaria ordena las versiones de cada canal."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("backup_ranking", ROOT / "scripts/backup_ranking.py")
ranking = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ranking)


def q(height=1080, fps=29.97, kbps=3000, ok=True, audio="aac", ac3=False, interlaced=False, stable=95, **extra):
    value = {"height": height, "width": height * 16 // 9, "fps": fps, "kbps": kbps, "ok": ok,
             "interlaced": interlaced, "audio": audio, "ac3": ac3, **extra}
    if stable is not None:
        # Tres muestras: desde ahí manda lo medido (2026-12-13).
        value["estabilidad"] = {"dias": [stable] * 3, "puntaje": stable, "cortes": 0, "errores": 0}
    return value


def copy(tvg_id, quality, url=None):
    return {"tvg_id": tvg_id, "url": url or f"http://x/{tvg_id}.m3u8", "source_name": tvg_id, "quality": quality}


class RankKeyTest(unittest.TestCase):
    def test_ac3_gives_preference(self):
        # 2026-12-08: «en general a las IP con AC3»: un empujón, no un criterio que mande solo.
        self.assertEqual(ranking.score(q(1080)) + 5, ranking.score(q(1080, ac3=True)))
        self.assertLess(ranking.rank_key(q(480, kbps=800, ac3=True)), ranking.rank_key(q(1080, kbps=6000)))

    def test_51_audio_gives_positive_points(self):
        self.assertEqual(ranking.score(q(1080)) + 5,
                         ranking.score(q(1080, audio_channels=6)))
        self.assertEqual(ranking.score(q(1080)) + 5,
                         ranking.score(q(1080, audio_channels=8)))
        self.assertEqual(ranking.score(q(1080)), ranking.score(q(1080, audio_channels=2)))
        # AC3 y 5.1 suman aparte (+5 cada uno).
        self.assertEqual(ranking.score(q(1080, ac3=True, audio_channels=6)),
                         ranking.score(q(1080)) + 10)

    def test_51_in_any_track_gives_positive_points(self):
        # 2026-12-28: el +5 lo da cualquier pista con 6+ canales, aunque la 1.ª (audio_channels) sea 2.
        self.assertEqual(ranking.score(q(1080)) + 5,
                         ranking.score(q(1080, audio_channels=2, audio_51=True)))
        self.assertEqual(ranking.score(q(1080)) + 5, ranking.score(q(1080, audio_51=True)))
        # audio_51 explícito manda sobre audio_channels: false no suma aunque la 1.ª declare 6.
        self.assertEqual(ranking.score(q(1080)),
                         ranking.score(q(1080, audio_channels=6, audio_51=False)))
        # Mediciones viejas sin audio_51: cae a audio_channels ≥ 6.
        self.assertEqual(ranking.score(q(1080)) + 5,
                         ranking.score(q(1080, audio_channels=6)))
        self.assertEqual(ranking.score(q(1080)), ranking.score(q(1080, audio_channels=2)))
        self.assertTrue(ranking.is_surround({"audio_51": True, "audio_channels": 2}))
        self.assertFalse(ranking.is_surround({"audio_51": False, "audio_channels": 6}))
        self.assertTrue(ranking.is_surround({"audio_channels": 6}))
        self.assertFalse(ranking.is_surround({"audio_channels": 2}))
        self.assertFalse(ranking.is_surround({}))

    def test_51_bonus_is_independent_of_audio_language(self):
        # El castigo por falta de español sigue aparte; el 5.1 suma en cualquier idioma.
        self.assertEqual(ranking.score(q(1080)) - 15 + 5,
                         ranking.score(q(1080, audio_51=True, audio_langs=["eng"])))
        self.assertEqual(ranking.score(q(1080, audio_langs=["eng"])) + 5,
                         ranking.score(q(1080, audio_51=True, audio_langs=["eng"])))
        self.assertEqual(ranking.score(q(1080)) + 5,
                         ranking.score(q(1080, audio_51=True, audio_langs=["eng", "spa"])))

    def test_51_does_not_override_missing_audio(self):
        # Sin audio confirmado sigue valiendo 0 total, aunque haya 5.1 o AC3.
        self.assertEqual(0.0, ranking.score(q(1080, audio="", audio_51=True)))
        self.assertEqual(0.0, ranking.score(q(1080, audio="", audio_channels=6, audio_51=True)))

    def test_ac3_and_51_in_any_track_add_up(self):
        self.assertEqual(ranking.score(q(1080)) + 10,
                         ranking.score(q(1080, ac3=True, audio_channels=2, audio_51=True)))

    def test_ac3_host_gives_preference_to_all_its_versions(self):
        # «las señales que vengan de la misma IP que viene Cartoon Network ahora con AC3».
        versions = [(f"http://177.234.218.66:8084/{n}/index.m3u8", q(ac3=True)) for n in range(4)]
        versions += [("http://9.9.9.9:8000/a.m3u8", q(ac3=True)), ("http://9.9.9.9:8000/b.m3u8", q()),
                     ("http://9.9.9.9:8000/c.m3u8", q()), ("http://8.8.8.8/x.m3u8", q(ac3=True))]
        hosts = ranking.ac3_hosts(versions)
        self.assertEqual({"177.234.218.66"}, set(hosts))
        self.assertEqual(ranking.score(q()) + 10, ranking.score(q(), "http://177.234.218.66:8084/z.m3u8", hosts))
        entry = {"display_name": "Cartoon Network", "principal_quality": q(),
                 "backups": [copy("a", q(ac3=True), "http://177.234.218.66:8084/a.m3u8")]}
        swap = ranking.order_channel(entry, "http://1.1.1.1/p.m3u8", "d1", hosts)
        self.assertEqual("http://177.234.218.66:8084/a.m3u8", swap["url"])
        self.assertIsNone(ranking.order_channel(entry, "http://1.1.1.1/p.m3u8", "d2", hosts))

    def test_espn_rule_beats_ac3(self):
        hosts = frozenset({"177.234.218.66"})
        entry = {"display_name": "ESPN", "principal_quality": q(720, 59.94),
                 "backups": [copy("a", q(1080, 29.97, ac3=True), "http://177.234.218.66:8084/a.m3u8")]}
        ranking.move_dead_copies(entry, "2026-12-08 15:00 UTC")
        self.assertEqual([], entry["backups"])

    def test_stability_and_quality_weigh_the_same(self):
        # 2026-12-08: «no me sirve buena estabilidad si se ve horrendo».
        self.assertEqual(95.0, ranking.score(q(1080, kbps=6000, stable=90)))   # (90 + 100) / 2
        self.assertEqual(80.0, ranking.score(q(1080, kbps=6000, stable=60)))   # (60 + 100) / 2
        self.assertEqual(78.5, ranking.score(q(720, kbps=2000, stable=95)))    # (95 + (80·0,4 + 50·0,6)) / 2
        self.assertGreater(ranking.score(q(1080, kbps=6000, stable=80)), ranking.score(q(360, kbps=600, stable=100)))
        ordered = [q(1080, kbps=6000, stable=100), q(720, kbps=4000, stable=95), q(1080, kbps=9000, stable=70),
                   q(480, kbps=800, stable=60), q(1080, kbps=9000, audio="", stable=100), q(ok=False)]
        self.assertEqual(ordered, sorted(ordered, key=ranking.rank_key, reverse=True))

    def test_confirmed_no_audio_scores_zero_total(self):
        # 2026-12-28: «si algo no tiene audio (confirmado) obtenga 0 puntos totales».
        silent = q(1080, kbps=9000, stable=100, audio="")
        self.assertEqual(0.0, ranking.score(silent))
        self.assertEqual(0.0, ranking.score(silent, "http://177.234.218.66:8084/x.m3u8",
                                             frozenset({"177.234.218.66"}), True))
        self.assertEqual(40, ranking.stability_points(silent))


    def test_high_bitrate_720_beats_low_bitrate_1080(self):
        # Star Channel: 1080p 2.487 kbps contra 720p 3.807 kbps, ambos estables.
        principal = q(1080, kbps=2487, stable=100)
        challenger = q(720, kbps=3807, stable=100)
        self.assertGreater(ranking.score(challenger), ranking.score(principal) + ranking.SWAP_MARGIN)
        entry = {"display_name": "Star Channel", "principal_quality": principal,
                 "backups": [copy("a", challenger)]}
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual("http://x/a.m3u8", swap["url"])
        self.assertEqual(720, entry["principal_quality"]["height"])
        self.assertEqual(3807, entry["principal_quality"]["kbps"])

    def test_visual_score_weighs_half_of_quality(self):
        low = q(1080, kbps=3000, stable=100, visual={"score": 40})
        high = q(720, kbps=3807, stable=100, visual={"score": 90})
        self.assertGreater(ranking.score(high), ranking.score(low))
        self.assertEqual(ranking.quality_points(high), 0.25 * 80 + 0.25 * 95.175 + 0.5 * 90)

    def test_unmeasured_stability_counts_as_regular(self):
        # 2026-12-13: sin medir vale 65 (antes 75) y una sola muestra se acerca de a poco.
        self.assertEqual(ranking.rank_key(q(1080, stable=None)), ranking.rank_key(q(1080, stable=65)))
        one = q(1080, stable=None)
        one["estabilidad"] = {"dias": [95], "puntaje": 95}
        self.assertEqual(75.0, ranking.stability_points(one))

    def test_recent_stability_weighs_the_last_five_samples(self):
        # 2026-12-28: 50 % de las últimas 5 muestras + 50 % de la ventana completa.
        quality = q(1080, stable=None)
        quality["estabilidad"] = {"dias": [100] * 16 + [50] * 5, "puntaje": 88}
        self.assertAlmostEqual(69.0476, ranking.stability_points(quality), places=3)
        self.assertEqual(1, ranking.stability_band(quality))
        # Con menos de 3 muestras se conserva el prior de 65 (2 muestras ficticias).
        short = q(1080, stable=None)
        short["estabilidad"] = {"dias": [100, 50], "puntaje": 75}
        self.assertEqual(70.0, ranking.stability_points(short))
        # El tope por audio confirmado ausente sigue mandando aunque lo reciente sea 100.
        silent = q(1080, audio="", stable=None)
        silent["estabilidad"] = {"dias": [100] * 21, "puntaje": 100}
        self.assertEqual(40, ranking.stability_points(silent))

    def test_one_failure_keeps_place_two_drop(self):
        good = q(1080)
        self.assertEqual(ranking.rank_key(good), ranking.rank_key(ranking.carry_failures(good, q(ok=False, height=0))))
        twice = ranking.carry_failures(ranking.carry_failures(good, q(ok=False)), q(ok=False))
        self.assertEqual((0,), ranking.rank_key(twice))

    def test_audio_51_survives_carry_and_last_ok_fallback(self):
        # 2026-12-28: audio_51=True con audio_channels=2 sobrevive a carry_quality y a una falla
        # (effective usa last_ok); el puntaje con falla conserva el +5.
        with_51 = ranking.carry_quality(None, q(1080, audio_channels=2, audio_51=True),
                                        "2026-12-28 09:15 UTC")
        self.assertTrue(with_51["audio_51"])
        failed = ranking.carry_quality(with_51, q(ok=False, height=0, stable=None), "2026-12-28 23:30 UTC")
        self.assertFalse(failed["ok"])
        self.assertTrue(failed["last_ok"]["audio_51"])
        self.assertTrue(ranking.is_surround(ranking.effective(failed)))
        self.assertEqual(2, ranking.effective(failed)["audio_channels"])
        without = ranking.carry_quality(None, q(1080, audio_channels=2), "2026-12-28 09:15 UTC")
        failed_without = ranking.carry_quality(without, q(ok=False, height=0, stable=None),
                                               "2026-12-28 23:30 UTC")
        self.assertEqual(ranking.score(failed_without) + 5, ranking.score(failed))
        # El dict del día que falla no inventa audio_51: solo lo conserva en last_ok.
        self.assertNotIn("audio_51", {key: value for key, value in failed.items() if key != "last_ok"})

    def test_old_measurements_without_audio_are_not_penalized(self):
        old = {"height": 1080, "fps": 29.97, "kbps": 3000, "ok": True}
        self.assertEqual(ranking.rank_key(q(1080, stable=None)), ranking.rank_key(old))

    def test_stability_is_the_average_of_the_last_seven_days(self):
        quality = None
        for points in (100, 100, 75, 100, 100, 100, 100, 50):
            quality = ranking.carry_quality(quality, {**q(stable=None), "estabilidad_hoy": {
                "segundos": 30.0, "cortes": 1, "errores": 0, "puntaje": points}})
        # 2026-12-13: tres mediciones al día; se guardan las últimas 21 muestras.
        self.assertEqual([100, 100, 75, 100, 100, 100, 100, 50], quality["estabilidad"]["dias"])
        self.assertEqual(91, quality["estabilidad"]["puntaje"])
        self.assertNotIn("estabilidad_hoy", quality)
        failed = ranking.carry_quality(quality, q(ok=False, height=0, stable=None))
        self.assertEqual(0, failed["estabilidad"]["dias"][-1])
        self.assertNotIn("estabilidad", failed["last_ok"])

    def test_quality_is_the_average_of_the_last_good_days(self):
        # 2026-12-11: una ventana de 8 s salta mucho entre días; se promedia como la estabilidad.
        quality = None
        for day, kbps in ((1, 6000), (2, 3000), (3, 6000), (4, 1000), (5, 4000)):
            quality = ranking.carry_quality(quality, q(1080, kbps=kbps, stable=None),
                                            f"2026-12-{day:02d} 09:15 UTC")
        # Ultimas 4 buenas (3000→70, 6000→100, 1000→50, 4000→80): promedio 75.
        self.assertEqual([70.0, 100.0, 50.0, 80.0], quality["calidad"]["dias"])
        self.assertEqual(75.0, quality["calidad"]["puntaje"])
        self.assertEqual(75.0, ranking.quality_points(quality))
        # Re-correr el mismo día reemplaza la muestra del día, no la duplica.
        quality = ranking.carry_quality(quality, q(1080, kbps=6000, stable=None), "2026-12-05 22:00 UTC")
        self.assertEqual([70.0, 100.0, 50.0, 100.0], quality["calidad"]["dias"])
        # Una falla no suma muestra: manda el promedio guardado en last_ok.
        failed = ranking.carry_quality(quality, q(ok=False, height=0, stable=None), "2026-12-06 09:15 UTC")
        self.assertEqual(quality["calidad"]["dias"], failed["last_ok"]["calidad"]["dias"])
        self.assertEqual(80.0, ranking.quality_points(failed))
        # Al volver a abrir, el historial se retoma desde last_ok, no parte de cero.
        back = ranking.carry_quality(failed, q(1080, kbps=6000, stable=None), "2026-12-07 09:15 UTC")
        self.assertEqual([100.0, 50.0, 100.0, 100.0], back["calidad"]["dias"])

    def test_persistable_matches_update_m3u_rule(self):
        self.assertTrue(ranking.is_persistable_url("http://1.2.3.4:8000/play/a0/index.m3u8"))
        for url in ("tvvoo://channel/x", "https://x/a.m3u8?token=1", "https://x/sunshine/a.m3u8", ""):
            self.assertFalse(ranking.is_persistable_url(url), url)


class OrderChannelTest(unittest.TestCase):
    def entry(self, principal, *copies):
        return {"display_name": "AXN", "source_name": "principal", "principal_quality": principal,
                "backups": list(copies)}

    def test_copies_sorted_by_quality_stably(self):
        entry = self.entry(q(1080, 59.94), copy("a", q(720)), copy("b", q(ok=False)), copy("c", q(1080, kbps=6000)),
                           copy("d", q(720)))
        self.assertIsNone(ranking.order_channel(entry, None, "d1"))
        self.assertEqual(["c", "a", "d", "b"], [item["tvg_id"] for item in entry["backups"]])

    def test_clear_win_needed_to_change_principal(self):
        entry = self.entry(q(720, stable=90), copy("a", q(1080, kbps=6000, stable=100)))
        # 2026-12-28: una sola medición basta para cambiar si la copia gana por 10 o más.
        change = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual(("a", "mejor versión medida"), (change["slot"], change["why"]))
        entry = self.entry(q(1080, kbps=6000, stable=92), copy("a", q(1080, kbps=6000, stable=100)))
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d1"))
        self.assertNotIn("candidata", entry)

    def test_confirmed_silent_copy_cannot_replace_audio_principal(self):
        # Antes del 2026-12-28 esta copia habría ganado por 13 puntos; sin audio confirmado vale 0.
        entry = self.entry(q(720, kbps=800, stable=70),
                           copy("silent", q(1080, kbps=6000, stable=100, audio="")))
        for day in ("d1", "d2", "d3"):
            self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", day))
        self.assertNotIn("candidata", entry)

    def test_stable_first(self):
        # 2026-12-24 («se están pegando»; tarjeta «Sí, estable primero»): una copia que se corta no
        # quita una principal estable por nítida que sea, y una principal inestable cede ante una
        # estable aunque no le gane por 10 puntos.
        entry = self.entry(q(480, kbps=900, stable=100), copy("a", q(1080, kbps=6000, stable=85)))
        ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d2"))
        # Star 2026-12-24: 720p 3,9 Mbps con 56 de estabilidad frente a 1080i 1,8 Mbps con 100.
        entry = self.entry(q(720, kbps=3900, stable=56), copy("a", q(1080, kbps=1800, interlaced=True, stable=100)),
                           copy("b", q(1080, kbps=6000, stable=70)))
        change = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual(("a", "estable primero"), (change["slot"], change["why"]))
        # Sin ninguna estable, manda el puntaje como siempre.
        entry = self.entry(q(480, kbps=900, stable=70), copy("a", q(1080, kbps=6000, stable=75)))
        change = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual(("a", "mejor versión medida"), (change["slot"], change["why"]))

    def test_recent_instability_swaps_discovery_chile_by_stable_first(self):
        # 2026-12-28, caso del usuario: el promedio de 7 días de la principal sigue sobre 90,
        # pero la caída reciente la deja inestable y la copia estable entra por «estable primero».
        principal = q(1080, fps=29.97, kbps=2810, interlaced=True)
        principal["estabilidad"] = {"v": 2, "dias": [100, 100, 83, 100, 92, 83, 83, 100, 83],
                                    "puntaje": 92}
        backup = q(1080, fps=29.97, kbps=2954, interlaced=True)
        backup["estabilidad"] = {"v": 2, "dias": [100, 100, 100, 0, 100, 100, 100, 100, 100],
                                 "puntaje": 89}
        self.assertLess(ranking.stability_points(principal), ranking.STABLE)
        self.assertGreaterEqual(ranking.stability_points(backup), ranking.STABLE)
        self.assertEqual((1, 2), (ranking.stability_band(principal), ranking.stability_band(backup)))
        entry = {"display_name": "Discovery Chile", "group": "Documentales",
                 "principal_quality": principal, "backups": [copy("3fa8", backup)]}
        change = ranking.order_channel(entry, "http://x/p.m3u8", "2026-12-28 23:30 UTC")
        self.assertEqual(("3fa8", "estable primero"), (change["slot"], change["why"]))

    def test_principal_changes_after_one_measurement(self):
        entry = self.entry(q(720, kbps=800), copy("a", q(1080, kbps=5000)), copy("b", q(1080)))
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual({"url": "http://x/a.m3u8", "slot": "a", "old_url": "http://x/p.m3u8",
                          "why": "mejor versión medida"}, swap)
        self.assertNotIn("candidata", entry)
        self.assertEqual(5000, entry["principal_quality"]["kbps"])
        self.assertEqual("a", entry["source_name"])
        self.assertEqual(["b", "a"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual("http://x/p.m3u8", entry["backups"][1]["url"])

    def test_legacy_candidate_is_cleared_with_one_measurement(self):
        # Desde 2026-12-28 no se guarda candidata: la copia que gana por 10 cambia en el acto.
        entry = self.entry(q(720, kbps=800), copy("a", q(1080, kbps=5000)))
        entry["candidata"] = {"url": "http://x/a.m3u8", "tvg_id": "a", "mediciones": 1,
                              "ultima": "2026-12-08 05:09 UTC"}
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "2026-12-08 05:09 UTC")
        self.assertEqual("http://x/a.m3u8", swap["url"])
        self.assertNotIn("candidata", entry)

    def test_principal_with_two_failures_can_be_replaced(self):
        # Con una falla se la respeta (bloqueo de país); con dos seguidas, la copia que le
        # gana claro a su última medición buena le quita el puesto en la misma medición.
        principal = q(720, kbps=800)
        principal["ok"] = False
        principal["fails"] = 2
        principal["last_ok"] = q(720, kbps=800)
        principal["estabilidad"] = {"dias": [95, 95, 95], "puntaje": 95, "cortes": 0, "errores": 0}
        entry = {"display_name": "AXN", "source_name": "p", "principal_quality": principal,
                 "backups": [copy("a", q(1080, kbps=6000))]}
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "2026-12-08 09:15 UTC")
        self.assertEqual("http://x/a.m3u8", swap["url"])
        self.assertNotIn("candidata", entry)

    def test_failing_copy_cannot_become_principal(self):
        entry = self.entry(q(720, kbps=800), copy("a", q(1080)))
        entry["backups"][0]["quality"] = q(ok=False)
        entry["backups"][0]["quality"]["fails"] = 2
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d2"))
        self.assertNotIn("candidata", entry)

    def test_principal_kept_when_it_does_not_open_or_is_fixed(self):
        # Desde EE. UU. puede ser bloqueo por país: no se cambia una principal que no abrió.
        for principal, extra, url in ((q(ok=False), {}, "http://x/p.m3u8"),
                                      (q(480), {"orden_fijo": True}, "http://x/p.m3u8"),
                                      (q(480), {}, "tvvoo://channel/x"),
                                      (q(480), {}, None)):
            entry = {**self.entry(principal, copy("a", q(1080))), **extra}
            for day in ("d1", "d2", "d3"):
                self.assertIsNone(ranking.order_channel(entry, url, day))

    def test_manual_principal_is_kept_while_it_opens(self):
        # 2026-12-08: «promover a principal» desde la app; la medición diaria no la cambia.
        entry = {**self.entry(q(480, kbps=800), copy("a", q(1080, kbps=6000))),
                 "principal_manual": {"url": "http://x/p.m3u8", "desde": "2026-12-08"}}
        for day in ("d1", "d2", "d3"):
            self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", day))
        self.assertIn("principal_manual", entry)
        self.assertNotIn("candidata", entry)

    def test_manual_principal_released_after_two_failures_or_url_change(self):
        failing = q(ok=False)
        failing["fails"] = 2
        entry = {**self.entry(failing, copy("a", q(1080))), "principal_manual": {"url": "http://x/p.m3u8"}}
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d1"))
        self.assertNotIn("principal_manual", entry)
        moved = {**self.entry(q(480, kbps=800), copy("a", q(1080, kbps=6000))),
                 "principal_manual": {"url": "http://x/otra.m3u8"}}
        swap = ranking.order_channel(moved, "http://x/p.m3u8", "d1")
        self.assertNotIn("principal_manual", moved)
        self.assertEqual("http://x/a.m3u8", swap["url"])

    def test_espn_rule_beats_manual_principal(self):
        entry = {"display_name": "ESPN 2", "principal_quality": q(1080, 29.97),
                 "backups": [copy("a", q(720, 59.94))], "principal_manual": {"url": "http://x/p.m3u8"}}
        swap = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual("http://x/a.m3u8", swap["url"])
        self.assertNotIn("principal_manual", entry)

    def test_order_all_pins_new_url_in_stream_overrides(self):
        backups = {"channels": {"b": self.entry(q(720, kbps=800), copy("a", q(1080)))}}
        streams = {"schema": 1, "channels": {}}
        urls = {"b": "http://x/p.m3u8"}
        self.assertEqual(["b"], ranking.order_all(backups, urls, streams, "2026-12-07 09:15 UTC"))
        self.assertEqual([], ranking.order_all(backups, urls, streams, "2026-12-08 09:15 UTC"))
        self.assertEqual("http://x/a.m3u8", streams["channels"]["b"]["url"])
        self.assertIn("2026-12-07", streams["channels"]["b"]["reason"])


class TrashTest(unittest.TestCase):
    def failing(self, previous, day):
        return ranking.carry_quality(previous, q(ok=False, height=0, stable=None), f"2026-12-{day:02d} 09:15 UTC")

    def test_copy_without_signal_for_seven_days_goes_to_trash_and_comes_back(self):
        # Abrió alguna vez desde GitHub (tiene last_ok): sí puede ir a la papelera.
        dead = copy("a", ranking.carry_quality(None, q(), "2026-11-30 09:15 UTC"))
        entry = {"backups": [copy("b", q()), dead]}
        for day in range(1, 7):
            dead["quality"] = self.failing(dead["quality"], day)
            ranking.move_dead_copies(entry, f"2026-12-{day:02d} 09:15 UTC")
            self.assertEqual(["b", "a"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual("2026-12-01", dead["quality"]["sin_senal_desde"])
        dead["quality"] = self.failing(dead["quality"], 7)
        self.assertEqual((1, 0), ranking.move_dead_copies(entry, "2026-12-07 09:15 UTC"))
        self.assertEqual(["b"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual("2026-12-07", entry["papelera"][0]["papelera_desde"])
        # Una prueba diaria: el día que abre vuelve a los respaldos.
        entry["papelera"][0]["quality"] = ranking.carry_quality(dead["quality"], q(), "2026-12-09 09:15 UTC")
        self.assertEqual((0, 1), ranking.move_dead_copies(entry, "2026-12-09 09:15 UTC"))
        self.assertNotIn("papelera", entry)
        self.assertNotIn("papelera_desde", entry["backups"][1])
        self.assertNotIn("sin_senal_desde", entry["backups"][1]["quality"])

    def test_copy_removed_in_the_app_does_not_come_back(self):
        # 2026-12-15: «Quitar este respaldo» desde la TV (señal que no corresponde): aunque abra, no
        # vuelve solo a los respaldos.
        removed = copy("a", q())
        removed.update(papelera_desde="2026-12-15", papelera_motivo=ranking.TRASH_MANUAL)
        entry = {"backups": [copy("b", q())], "papelera": [removed]}
        self.assertEqual((0, 0), ranking.move_dead_copies(entry, "2026-12-16 09:15 UTC"))
        self.assertEqual(["b"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual(["a"], [item["tvg_id"] for item in entry["papelera"]])

    def test_espn_feed_without_the_720p60_rule_keeps_480i_copies(self):
        # 2026-12-24: «los 480p igual»: un feed con `regla_espn: false` no manda sus 480i a la papelera.
        sd = q()
        sd.update(height=480, width=720, fps=29.97, interlaced=True)
        entry = {"display_name": "ESPN 2 Chile", "regla_espn": False, "backups": [copy("a", sd)]}
        self.assertEqual((0, 0), ranking.move_dead_copies(entry, "2026-12-24 09:15 UTC"))
        self.assertFalse(ranking.is_espn(entry))

    def test_espn_from_another_feed_does_not_come_back(self):
        # 2026-12-23: «deja todo en chile»: un ESPN Norte/Sur sacado a mano no vuelve aunque abra.
        other = copy("a", q())
        other.update(papelera_desde="2026-12-23", papelera_motivo=ranking.TRASH_FEED)
        entry = {"backups": [copy("b", q())], "papelera": [other]}
        self.assertEqual((0, 0), ranking.move_dead_copies(entry, "2026-12-24 09:15 UTC"))
        self.assertEqual(["a"], [item["tvg_id"] for item in entry["papelera"]])

    def test_copy_below_720p_trashed_on_request_does_not_come_back(self):
        # 2026-12-26: «Todo lo confirmado sub mándalo a papelera»: aunque abra, no vuelve sola.
        sd = copy("a", q())
        sd.update(papelera_desde="2026-12-26", papelera_motivo=ranking.TRASH_SD)
        entry = {"backups": [copy("b", q())], "papelera": [sd]}
        self.assertEqual((0, 0), ranking.move_dead_copies(entry, "2026-12-27 09:15 UTC"))
        self.assertEqual(["a"], [item["tvg_id"] for item in entry["papelera"]])

    def test_copy_that_never_opened_from_github_stays(self):
        # 2026-12-13: «evita que se caigan si no abren solo desde GitHub». Sin last_ok nunca abrió
        # desde EE. UU. (puede funcionar solo en Chile): se queda al final, no va a la papelera.
        dead = copy("a", None)
        entry = {"backups": [copy("b", q()), dead]}
        for day in range(1, 15):
            dead["quality"] = self.failing(dead["quality"], day)
            self.assertEqual((0, 0), ranking.move_dead_copies(entry, f"2026-12-{day:02d} 09:15 UTC"))
        self.assertEqual(["b", "a"], [item["tvg_id"] for item in entry["backups"]])
        self.assertNotIn("papelera", entry)

    def test_one_good_day_restarts_the_count(self):
        quality = self.failing(None, 1)
        quality = ranking.carry_quality(quality, q(), "2026-12-02 09:15 UTC")
        quality = self.failing(quality, 3)
        self.assertEqual("2026-12-03", quality["sin_senal_desde"])


class EspnRuleTest(unittest.TestCase):
    # 2026-12-08: «para los ESPN … máx. 1280 y sí o sí progresivo a 60 FPS, lo demás a papelera».
    def test_rule(self):
        self.assertTrue(ranking.meets_espn_rule(q(720, 59.94)))
        for quality in (q(1080, 59.94), q(1080, 29.97, interlaced=True), q(720, 29.97), q(720, 59.94, interlaced=True)):
            self.assertFalse(ranking.meets_espn_rule(quality), quality)
        self.assertIsNone(ranking.meets_espn_rule(q(ok=False)))

    def test_out_of_rule_copies_go_to_trash_and_principal_changes_now(self):
        entry = {"display_name": "ESPN 6", "source_name": "p", "principal_quality": q(1080, 29.97, interlaced=True),
                 "backups": [copy("a", q(1080, 30)), copy("b", q(720, 59.94, kbps=2000)),
                             copy("c", q(720, 59.94, kbps=4000)), copy("d", q(ok=False))]}
        backups = {"channels": {"e": entry}}
        streams = {"channels": {}}
        self.assertEqual(["e"], ranking.order_all(backups, {"e": "http://x/p.m3u8"}, streams, "2026-12-08 15:00 UTC"))
        self.assertEqual("http://x/c.m3u8", streams["channels"]["e"]["url"])
        self.assertIn("regla ESPN", streams["channels"]["e"]["reason"])
        self.assertEqual(59.94, entry["principal_quality"]["fps"])
        self.assertEqual(["b", "d"], [item["tvg_id"] for item in entry["backups"]])
        self.assertEqual({"a", "c"}, {item["tvg_id"] for item in entry["papelera"]})
        self.assertTrue(all(item["papelera_motivo"] == "regla ESPN" for item in entry["papelera"]))
        # La antigua principal quedó en la papelera con su URL; si un día cumple, vuelve.
        old = next(item for item in entry["papelera"] if item["url"] == "http://x/p.m3u8")
        old["quality"] = q(720, 59.94)
        self.assertEqual((0, 1), ranking.move_dead_copies(entry, "2026-12-09 09:15 UTC"))
        self.assertNotIn("papelera_motivo", entry["backups"][-1])

    def test_principal_kept_if_no_copy_meets_rule(self):
        entry = {"display_name": "ESPN 3", "principal_quality": q(1080, 29.97, interlaced=True),
                 "backups": [copy("a", q(1080, 30))]}
        self.assertEqual([], ranking.order_all({"channels": {"e": entry}}, {"e": "http://x/p.m3u8"}, {}, "2026-12-08 15:00 UTC"))
        self.assertEqual([], entry["backups"])

    def test_other_channels_keep_1080(self):
        entry = {"display_name": "AXN", "principal_quality": q(720), "backups": [copy("a", q(1080, 29.97, interlaced=True))]}
        ranking.move_dead_copies(entry, "2026-12-08 15:00 UTC")
        self.assertEqual(["a"], [item["tvg_id"] for item in entry["backups"]])


class ImprovementsTest(unittest.TestCase):
    """Mejoras del 2026-12-13 (pedido del usuario «Sí, aplica las propuestas»)."""

    def test_backups_alternate_servers_starting_away_from_the_principal(self):
        entry = {"display_name": "AXN", "group": "Cine", "principal_quality": q(1080, kbps=6000),
                 "backups": [copy("a1", q(1080, kbps=6000), "http://a/1.m3u8"),
                             copy("a2", q(1080, kbps=5900), "http://a/2.m3u8"),
                             copy("b1", q(720, kbps=4000), "http://b/1.m3u8"),
                             copy("x", q(ok=False), "http://b/x.m3u8")]}
        ranking.order_channel(entry, "http://a/p.m3u8", "d1")
        # La principal está en «a»: primero el mejor de otro servidor, luego se alterna.
        self.assertEqual(["b1", "a1", "a2", "x"], [item["tvg_id"] for item in entry["backups"]])

    def test_winner_is_chosen_by_score_not_by_server_order(self):
        entry = {"display_name": "AXN", "group": "Cine", "principal_quality": q(480, kbps=900, stable=95),
                 "backups": [copy("b1", q(720, kbps=4000), "http://b/1.m3u8"),
                             copy("a1", q(1080, kbps=6000), "http://a/1.m3u8")]}
        change = ranking.order_channel(entry, "http://a/p.m3u8", "d1")
        self.assertEqual("a1", change["slot"])
        self.assertNotIn("candidata", entry)

    def test_interlaced_1080_sits_between_720_and_1080(self):
        progressive = ranking.quality_points(q(1080, kbps=6000))
        interlaced = ranking.quality_points(q(1080, kbps=6000, interlaced=True))
        hd = ranking.quality_points(q(720, kbps=4000))
        self.assertGreater(progressive, interlaced)
        self.assertGreater(interlaced, hd)

    def test_sports_reward_60_fps(self):
        smooth, choppy = q(720, fps=59.94, kbps=4000), q(720, fps=25, kbps=4000)
        self.assertGreater(ranking.score(smooth, sports=True), ranking.score(choppy, sports=True))
        self.assertEqual(ranking.score(smooth), ranking.score(choppy))

    def test_slow_opening_costs_points(self):
        self.assertEqual(ranking.score(q()) - 10, ranking.score(q(abre_ms=12_000)))
        self.assertEqual(ranking.score(q()), ranking.score(q(abre_ms=2_000)))

    def test_audio_without_spanish_costs_points(self):
        self.assertEqual(ranking.score(q()) - 15, ranking.score(q(audio_langs=["eng"])))
        self.assertEqual(ranking.score(q()), ranking.score(q(audio_langs=["eng", "spa"])))
        self.assertEqual(ranking.score(q()), ranking.score(q(audio_langs=["und"])))

    def test_audio_51_in_secondary_track_can_decide_the_principal(self):
        # 1.ª pista estéreo + 5.1 en la 3.ª: audio_51=True da el +5 que desempata el margen de 10.
        principal = q(1080, kbps=6000, stable=90)  # 95
        entry = {"display_name": "Golden", "principal_quality": principal,
                 "backups": [copy("zx", q(1080, kbps=6000, stable=100, audio_channels=2, audio_51=True))]}
        change = ranking.order_channel(entry, "http://x/p.m3u8", "d1")
        self.assertEqual("zx", change["slot"])
        self.assertTrue(entry["principal_quality"]["audio_51"])
        self.assertEqual(2, entry["principal_quality"]["audio_channels"])
        # Sin el 5.1 en pista secundaria, la misma copia no le gana por 10 (100 < 95 + 10).
        entry = {"display_name": "Golden", "principal_quality": q(1080, kbps=6000, stable=90),
                 "backups": [copy("zx2", q(1080, kbps=6000, stable=100, audio_channels=2))]}
        self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", "d1"))


class ProgressivePreferenceTest(unittest.TestCase):
    """2026-12-28: «a igual bitrate y resolución dé más puntaje a un progresivo»."""

    def test_progressive_beats_interlaced_at_equal_resolution_and_bitrate(self):
        for height in (1080, 720, 576, 480):
            for visual in (None, {"score": 70}):
                for sports in (False, True):
                    with self.subTest(height=height, visual=bool(visual), sports=sports):
                        extra = {"visual": visual} if visual else {}
                        progressive = q(height, fps=29.97, kbps=4000, **extra)
                        interlaced = q(height, fps=59.94, kbps=4000, interlaced=True, **extra)
                        self.assertGreater(ranking.score(progressive, sports=sports),
                                           ranking.score(interlaced, sports=sports))

    def test_progressive_beats_interlaced_with_real_stored_fps(self):
        # En backups.json los entrelazados guardan fps medido 29,97; la preferencia no depende
        # del bono de fps ni de que el entrelazado declare 59,94 campos.
        for height in (1080, 720):
            for visual in (None, {"score": 70}):
                with self.subTest(height=height, visual=bool(visual)):
                    extra = {"visual": visual} if visual else {}
                    progressive = q(height, fps=29.97, kbps=4000, **extra)
                    interlaced = q(height, fps=29.97, kbps=4000, interlaced=True, **extra)
                    for sports in (False, True):
                        self.assertGreater(ranking.score(progressive, sports=sports),
                                           ranking.score(interlaced, sports=sports))

    def test_1080i_keeps_88_and_does_not_get_sports_bonus(self):
        progressive = q(1080, fps=29.97, kbps=6000, visual={"score": 80})
        interlaced = q(1080, fps=59.94, kbps=6000, visual={"score": 80}, interlaced=True)
        # 59,94 fps en 1080i son campos = 29,97 cuadros; el bono es para 50/60 fps progresivos.
        self.assertAlmostEqual(29.97, ranking.frame_fps(59.94, interlaced=True))
        self.assertAlmostEqual(25.0, ranking.frame_fps(50, interlaced=True))
        self.assertAlmostEqual(59.94, ranking.frame_fps(59.94))
        self.assertEqual(0.0, ranking.sports_points(interlaced))
        self.assertEqual(0.0, ranking.sports_points(progressive))
        self.assertEqual(ranking.SPORTS_FPS_BONUS, ranking.sports_points(q(1080, fps=59.94)))
        # 1080p vs 1080i iguales: 12 puntos de alto = 3 de calidad = 1,5 de puntaje con visual.
        self.assertEqual(88, ranking.INTERLACED_1080_POINTS)
        self.assertAlmostEqual(1.5, ranking.score(progressive, sports=True)
                               - ranking.score(interlaced, sports=True), places=1)

    def test_interlaced_does_not_replace_equal_progressive_principal(self):
        for height in (1080, 720):
            for group in ("Cine", "Deportes"):
                for visual in (None, {"score": 75}):
                    with self.subTest(height=height, group=group, visual=bool(visual)):
                        extra = {"visual": visual} if visual else {}
                        entry = {
                            "display_name": "AXN" if group == "Cine" else "TNT Sports",
                            "group": group,
                            "principal_quality": q(height, fps=29.97, kbps=4000, **extra),
                            "backups": [copy("a", q(height, fps=59.94, kbps=4000,
                                                    interlaced=True, **extra))],
                        }
                        for day in ("2026-12-28 09:15 UTC", "2026-12-29 09:15 UTC",
                                    "2026-12-30 09:15 UTC"):
                            self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", day))
                        self.assertNotIn("candidata", entry)

    def test_espn_feed_without_espn_rule_also_prefers_progressive(self):
        # ESPN 2 Colombia (`regla_espn: false`) sigue la regla de Deportes.
        extra = {"visual": {"score": 75}}
        entry = {
            "display_name": "ESPN 2 Colombia", "group": "Deportes", "regla_espn": False,
            "principal_quality": q(720, fps=29.97, kbps=4000, **extra),
            "backups": [copy("a", q(720, fps=59.94, kbps=4000, interlaced=True, **extra))],
        }
        self.assertTrue(ranking.is_sports(entry))
        self.assertFalse(ranking.is_espn(entry))
        for day in ("d1", "d2", "d3"):
            self.assertIsNone(ranking.order_channel(entry, "http://x/p.m3u8", day))
        self.assertNotIn("candidata", entry)

    def test_legacy_quality_history_is_adjusted_once(self):
        # Los promedios de calidad viejos de un 720i no traen el castigo nuevo; se descuenta al
        # leerlos y la primera medición los migra con `v` para no aplicar el castigo dos veces.
        visual, history = {"score": 70}, {"dias": [80.0], "puntaje": 80.0, "hasta": "2026-12-27"}
        progressive = q(720, kbps=4000, visual=visual)
        interlaced = q(720, kbps=4000, visual=visual, interlaced=True)
        progressive["calidad"] = dict(history)
        interlaced["calidad"] = dict(history)
        self.assertAlmostEqual(80.0, ranking.quality_points(progressive))
        self.assertAlmostEqual(77.6, ranking.quality_points(interlaced))   # 80 − 9,6 × 0,25
        self.assertGreater(ranking.score(progressive), ranking.score(interlaced))
        migrated = ranking.carry_quality(
            {"calidad": history, "visual": visual},
            q(720, kbps=4000, visual=visual, interlaced=True), "2026-12-28 09:15 UTC")
        self.assertEqual(2, migrated["calidad"]["v"])
        self.assertAlmostEqual(77.6, migrated["calidad"]["puntaje"])
        self.assertAlmostEqual(77.6, ranking.quality_points(migrated))
        again = ranking.carry_quality(
            migrated, q(720, kbps=4000, visual=visual, interlaced=True), "2026-12-28 23:30 UTC")
        self.assertAlmostEqual(77.6, ranking.quality_points(again))


if __name__ == "__main__":
    unittest.main()
