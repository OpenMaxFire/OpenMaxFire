"""Optional browser regression using Chromium, Playwright and a temporary simulator.

Run with OPENMAXFIRE_BROWSER_TESTS=1 and src, tests and the checkout on PYTHONPATH.
"""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

from openmaxfire.app.web import create_server
from openmaxfire.app.workspace import Workspace


@unittest.skipUnless(os.getenv("OPENMAXFIRE_BROWSER_TESTS") == "1", "Optional Chromium service test")
class ServiceBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=work / "ipe.json"))
        self.enterContext(patch("openmaxfire.app.workspace.list_serial_ports", return_value=[]))
        self.enterContext(patch("openmaxfire.app.workspace.SerialTransport", side_effect=AssertionError))
        self.app = self.enterContext(Workspace(work))
        self.enterContext(patch("openmaxfire.app.service.Pickit3", side_effect=AssertionError))
        self.enterContext(patch("openmaxfire.app.service.SerialTransport", side_effect=AssertionError))
        server = self.enterContext(create_server(self.app))
        worker = threading.Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        driver = self.enterContext(sync_playwright())
        browser = driver.chromium.launch(headless=True, executable_path=shutil.which("chromium"))
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1300, "height": 830})
        self.page.set_default_timeout(5000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(server.url)
        self.page.wait_for_selector("#waiting")
        self.assertFalse(self.app.run("info")["connection"]["simulated"])
        self.assertEqual(self.page.locator("#heatBars").count(), 0)
        self.page.click("#choose")
        self.page.wait_for_selector("#scan")
        self.assertTrue(self.page.is_disabled("#doConnect"))
        self.page.click("[data-mode=sim]")
        self.page.select_option("select[name=profile]", "2.06")
        self.page.click("#doConnect")
        self.page.wait_for_selector("#heatBars")
        self.page.click("[data-page=service]")
        self.page.wait_for_selector("#svcBackup")

    def tab(self, name):
        self.page.click(f".svc-tabs [data-service-tab={name}]")

    def assert_bench_rules(self, selector):
        text = self.page.inner_text(selector)
        for expected in ("off mains", "isolated low-voltage", "PICkit target power off",
                         "J3 and J5 may stay attached only on a fixture qualified for both cables",
                         "one at a time", "hold the PIC in reset", "does not provide electrical isolation",
                         "Disconnect all power and USB before changing wiring"):
            self.assertIn(expected, text)
        for obsolete in ("Only one service connection", "Disconnect the J3 cable", "Disconnect PICkit 3"):
            self.assertNotIn(obsolete, text)

    def confirm(self, *, custom=False):
        p = self.page
        p.click("#svcConfirm")
        expected = p.inner_text("#svcFlashForm label code")
        p.fill("#svcPhrase", "wrong")
        self.assertTrue(p.is_disabled("#svcWrite"))
        p.fill("#svcPhrase", expected)
        if custom:
            self.assertTrue(p.is_disabled("#svcWrite"))
            p.check("#svcCustomAck")
        p.click("#svcWrite")
        p.wait_for_selector("#svcBackup")
        self.assertFalse(self.app.service.status()["can_flash"])

    def test_pickit_setup_checks_locally_before_offering_a_read(self):
        p = self.page
        session = self.app.run("info")["connection"]["session_id"]
        launcher = self.app.directory / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": ""}))
        self.enterContext(patch("openmaxfire.programmer._default_ipecmd_paths", return_value=(launcher,)))
        external = []

        def block_external(route):
            external.append(route.request.url)
            route.abort()

        p.route("https://**", block_external)
        p.click("#svcSelect")
        p.click("#svcPickit")
        p.wait_for_selector("#svcCheckPickit")
        self.assertEqual(p.locator("#svcOpenForm").count(), 0)
        self.assertEqual(p.locator("#svcPower5V").count(), 0)
        links = p.locator("#svcSourceDetails a")
        self.assertGreaterEqual(links.count(), 1)
        for link in links.all():
            self.assertRegex(link.get_attribute("href"), r"^https://[\w.-]+\.microchip\.com/")
            self.assertEqual(link.get_attribute("target"), "_blank")
            self.assertIn("noreferrer", link.get_attribute("rel").split())
        launcher.touch(mode=0o700)
        p.click("#svcCheckPickit")
        p.wait_for_selector("#svcOpenForm")
        self.assertFalse(p.is_checked("#svcIsolated"))
        self.assertEqual(p.locator("#svcCheckPickit").count(), 0)
        self.assertEqual(self.app.run("info")["connection"]["session_id"], session)
        self.assertFalse(external)
        self.assertFalse(self.errors)

    def test_socket_power_is_confirmed_and_scoped_to_one_source(self):
        p = self.page
        launcher = self.app.directory / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        launcher.touch(mode=0o700)
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": str(launcher)}))
        opened = []
        run = self.app.run
        default = dict(mode="pickit", ack=True, expected_session_id=run("info")["connection"]["session_id"])

        def mock_socket(action, **params):
            # Keep the simulator for backup and preview. No programmer is opened.
            if action == "service-open":
                opened.append(params)
                action, params = "service-info", {}
            result = run(action, **params)
            if action in ("service-info", "service-backup", "service-plan") and opened:
                return dict(result, mode="pickit", phase="programmer", simulated=False,
                            power_5v=opened[-1].get("power_5v", False))
            return result

        self.enterContext(patch.object(self.app, "run", side_effect=mock_socket))
        p.click("#svcSelect")
        p.click("#svcLoader")
        p.wait_for_selector("#svcSourcePort")
        self.assert_bench_rules("#svcOpenForm")
        self.assertIn("release reset", p.inner_text("#svcOpenForm"))
        self.assertEqual(p.locator("#svcPower5V").count(), 0)
        p.click("#svcPickit")
        self.assertFalse(p.is_checked("#svcPower5V"))
        self.assert_bench_rules("#svcOpenForm")
        self.assertIn("Stop J3 traffic", p.inner_text("#svcOpenForm"))
        p.check("#svcIsolated")
        p.check("#svcPower5V")
        self.assertFalse(p.is_checked("#svcIsolated"))
        self.assertTrue(p.is_hidden("#svcBench"))
        self.assertIn("no other power, controller board, mains or J3 connection", p.inner_text("#svcOpenForm"))
        p.check("#svcIsolated")
        p.click("#svcOpenForm button[type=submit]")
        self.assertFalse(opened)
        p.check("#svcSocketOnly")
        p.click("#svcOpenForm button[type=submit]")
        p.get_by_text("5.0 V enabled", exact=True).wait_for()
        self.assertEqual(opened, [dict(default, power_5v=True, socket_only=True)])
        self.assertIn("Unplug PICkit USB", p.inner_text(".svc-grid"))
        p.click("#svcBackup")
        p.wait_for_selector(".svc-path")
        self.tab("flash")
        self.assertTrue(p.is_disabled("#svcRoute"))
        self.assertEqual(p.locator("#svcRoute option[value=j3]").count(), 0)
        p.click("#svcPreview")
        p.wait_for_selector("#svcConfirm")
        self.assertIn("5.0 V", p.inner_text("#svcReview"))
        p.click("#svcConfirm")
        self.assertIn("5.0 V", p.inner_text("#svcFlashForm"))
        p.click("#svcCancel")
        p.click("#svcSelect")
        p.click("#svcPickit")
        self.assertFalse(p.is_checked("#svcPower5V"))
        self.assertEqual(p.locator("#svcSocketOnly").count(), 0)
        p.check("#svcIsolated")
        p.click("#svcOpenForm button[type=submit]")
        p.get_by_text("5.0 V enabled", exact=True).wait_for(state="hidden")
        self.assertEqual(opened[1:], [default])
        self.assertFalse(self.errors)

    def test_qualified_fixture_separates_j3_transfer_and_j5_readback(self):
        p = self.page
        p.click("#svcBackup")
        p.wait_for_selector(".svc-path")
        run = self.app.run
        pending = False

        def mock_fixture(action, **params):
            # Present a simulated backup as board data to exercise the prompts.
            if action == "ports":
                return {"ports": [{"device": "MOCK", "description": "Test fixture"}]}
            if action.startswith("service-") and action not in ("service-info", "service-plan"):
                raise AssertionError(action)
            if action == "service-plan":
                self.assertEqual(params.pop("port"), "MOCK")
            data = run(action, **params)
            if action in ("service-info", "service-plan"):
                return dict(data, mode="pickit", phase="programmer", simulated=False, verification_pending=pending)
            return data

        self.enterContext(patch.object(self.app, "run", side_effect=mock_fixture))
        p.click("#navigation [data-page=service]")
        p.get_by_text("Programmer connected", exact=True).wait_for()
        self.tab("flash")
        p.select_option("#svcOperation", "firmware")
        p.select_option("#svcRoute", "j3")
        p.select_option("#svcPort", "MOCK")
        p.select_option("#svcVersion", "2.70")
        self.assert_bench_rules("#svcChoices")
        self.assertIn("keep serial traffic idle until the PICkit finishes", p.inner_text("#svcChoices"))
        p.click("#svcPreview")
        p.click("#svcConfirm")
        self.assert_bench_rules("#svcFlashForm")
        self.assertIn("release reset", p.inner_text("#svcFlashForm"))
        self.assertFalse(p.is_checked("#svcFlashAck"))
        self.assertTrue(p.is_disabled("#svcWrite"))
        p.click("#svcCancel")
        pending = True
        p.click("#navigation [data-page=service]")
        p.click("#svcDetect")
        self.assert_bench_rules("#svcVerifyForm")
        self.assertIn("Stop J3 traffic", p.inner_text("#svcVerifyForm"))
        self.assertFalse(p.is_checked("#svcVerifyAck"))
        self.assertFalse(self.errors)

    def test_full_backup_plan_entry_and_custom_j3(self):
        from test_service_images import synthetic_custom_hex

        p = self.page
        self.tab("flash")
        self.assertIn("Flashing locked", p.inner_text("#view"))
        self.tab("backup")
        p.click("#svcBackup")
        p.wait_for_selector(".svc-path")
        self.tab("settings")
        self.assertTrue(p.is_checked("#svcUpdateFormat"))
        p.uncheck("#svcUpdateFormat")
        with p.expect_request(lambda r: r.method == "POST" and r.post_data_json.get("action") == "service-plan") as plan:
            p.click("#svcPreview")
        self.assertIs(plan.value.post_data_json["params"]["update_format"], False)
        p.wait_for_selector(".svc-migration")
        p.check("#svcUpdateFormat")
        self.assertEqual(p.locator(".svc-migration").count(), 0)
        p.select_option("#svcVersion", "2.71")
        p.select_option("#svcLoaderChoice", "omf1")
        self.assertEqual(p.inner_text("#svcLoaderChoice option:checked"), "OMF-BL v1.0")
        p.check("#svcPatch")
        p.click("#svcPreview")
        p.wait_for_selector(".svc-migration")
        self.assertIn("05 → 07", p.inner_text("#svcReview"))
        self.tab("flash")
        self.assertTrue(p.is_enabled("#svcConfirm"))
        p.select_option("#svcVersion", "2.70")
        self.assertEqual(p.locator("#svcConfirm").count(), 0)
        p.click("#svcPreview")
        self.confirm()
        self.tab("boot")
        p.click("#svcEnter")
        p.wait_for_selector("#navigation [data-page=overview]:disabled")
        self.assertIn("In bootloader mode", p.inner_text("#view"))
        self.tab("backup")
        p.click("#svcBackup")
        p.wait_for_selector(".svc .pill.good")
        self.tab("flash")
        p.select_option("#svcRoute", "j3")
        self.assertTrue(p.is_checked("#svcUpdateFormat"))
        self.assertEqual(p.locator("[data-file=settings]").count(), 1)
        p.select_option("#svcVersion", "custom")
        self.assertEqual(p.locator("#svcUpdateFormat").count(), 0)
        self.assertTrue(p.is_disabled("#svcPreview"))
        self.assertEqual(p.locator("#svcPatch").count(), 0)
        p.set_input_files("[data-file=file]", {
            "name": "idle.hex", "mimeType": "text/plain", "buffer": synthetic_custom_hex(),
        })
        p.click("#svcPreview")
        self.confirm(custom=True)
        self.assertTrue(self.app.service.status()["unsupported"])
        self.assertTrue(p.is_disabled("[data-page=overview]"))
        self.assertFalse(self.errors)

    def test_mobile_unknown_application_and_disconnect(self):
        p = self.page
        p.set_viewport_size({"width": 320, "height": 720})
        p.click("#svcSelect")
        p.click("#svcUnknown")
        p.wait_for_selector('.svc a[href^="mailto:"]')
        self.assertIn("2.73", p.inner_text("#view"))
        self.assertEqual(p.locator(".svc-tabs button").count(), 2)
        self.assertTrue(p.is_disabled("[data-page=overview]"))
        self.assertFalse(p.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        p.reload()
        p.wait_for_selector("#svcBackup")
        self.assertTrue(p.is_disabled("[data-page=overview]"))
        self.tab("flash")
        self.assertIn("Flashing locked", p.inner_text("#view"))
        p.click("#source")
        p.click("#disconnect")
        p.get_by_text("No source", exact=True).wait_for()
        self.assertTrue(p.is_enabled("[data-page=overview]"))
        self.assertIn("No source", p.inner_text("#view"))
        self.assertFalse(self.errors)

    def test_loader_only_program_backup_firmware_and_full_restore(self):
        p = self.page
        p.click("#svcBackup")
        p.wait_for_selector(".svc .pill.good")
        original = Path(self.app.service.path) / "controller.hex"
        self.tab("flash")
        p.select_option("#svcOperation", "bootloader")
        self.assertTrue(p.is_disabled("#svcRoute"))
        self.assertEqual(p.locator("#svcUpdateFormat, #svcVersion").count(), 0)
        p.select_option("#svcLoaderChoice", "omf11")
        p.click("#svcPreview")
        p.wait_for_selector(".svc-migration")
        self.assertIn("Keep the current firmware and settings", p.inner_text("#svcReview"))
        self.confirm()
        self.assertIn("OMF-BL v1.1", p.inner_text(".svc-facts"))
        self.assertEqual(self.app.service.version, "2.06")
        p.click("#svcProgramBackup")
        p.get_by_text("Program backup verified", exact=True).wait_for()
        self.assertFalse((Path(self.app.service.path) / "controller.hex").exists())
        self.tab("flash")
        for field, value in (("Operation", "firmware"), ("Route", "j3"), ("LoaderChoice", "omf11")):
            self.assertEqual(p.input_value("#svc" + field), value)
            self.assertTrue(p.is_disabled("#svc" + field))
        self.assertTrue(p.is_checked("#svcUpdateFormat"))
        p.select_option("#svcVersion", "2.70")
        p.click("#svcPreview")
        self.confirm()
        self.assertEqual(self.app.service.version, "2.70")
        self.assertEqual(self.app.service.loader, "omf11")
        p.click("#svcBackup")
        p.wait_for_selector(".svc .pill.good")
        self.tab("flash")
        p.select_option("#svcOperation", "restore")
        self.assertTrue(p.is_disabled("#svcPreview"))
        self.assertEqual(p.locator("#svcVersion, #svcLoaderChoice").count(), 0)
        p.set_input_files("[data-file=file]", original)
        p.click("#svcPreview")
        p.wait_for_selector(".svc-migration")
        self.assertIn("Restore backup", p.inner_text("#svcReview"))
        self.confirm()
        self.assertEqual((self.app.service.version, self.app.service.loader), ("2.06", "stock"))
        log = (self.app.directory / "logs/activity.jsonl").read_text()
        rows = [json.loads(line) for line in log.splitlines()]
        flashes = [row["operation"] for row in rows
                   if row["action"] == "service-flash" and row["outcome"] == "completed"]
        self.assertEqual(flashes, ["bootloader", "firmware", "restore"])
        self.assertNotIn("controller.hex", log)
        self.assertFalse(self.errors)
