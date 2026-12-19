"""Offline end-to-end checks with optional Playwright and Chromium, using a disposable simulator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import threading

from openmaxfire.app.web import create_server
from openmaxfire.app.workspace import Workspace


def check(page, output):
    def capture(name):
        if output:
            page.evaluate("document.fonts.ready")
            page.screenshot(path=output / f"{name}.png", full_page=True, animations="disabled")

    def navigate(name):
        if page.viewport_size["width"] < 800:
            page.locator("#menu").click()
        page.locator(f'#navigation [data-page="{name}"]').click()
        page.locator(f'#navigation [data-page="{name}"][aria-current=page]').wait_for(state='attached')
        page.wait_for_selector('[data-loading]', state='detached')
        page.wait_for_timeout(100)
        width = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert width == 0, f"{name} overflows by {width} pixels"
        print(name, flush=True)
        if page.viewport_size["width"] >= 800 and name != "overview":
            capture(name)

    page.wait_for_selector('#heatBars')
    page.wait_for_timeout(350)
    capture('overview')
    routes = ['telemetry', 'flue', 'faults', 'logs', 'replay', 'diagnostics', 'checkout', 'settings',
              'calibration', 'backups']
    from playwright.sync_api import expect

    get = page.locator

    def click(selector):
        get(selector).click()

    def downloaded(selector):
        with page.expect_download() as dl:
            click(selector)
        file = dl.value
        assert file.failure() is None
        body = file.path().read_bytes()
        assert body
        return dict(name=file.suggested_filename, mimeType='text/plain', buffer=body)

    def apply_setting():
        click('#cfg-apply')
        get('#cfg-saved').wait_for()
        click('#closeModal')

    click('[data-metric="1"]')
    expect(get('#legend')).to_contain_text('Exhaust fan')
    get('#period').select_option('300')
    click('#pause')
    expect(get('[data-level="6"]')).to_be_disabled()
    click('#pause')
    click('[data-level="6"]')
    expect(get('#selection')).to_have_text('Level 6')
    expect(get('#heat')).to_have_text('6')
    expect(get('#modal')).not_to_be_visible()
    click('#controlHelp')
    get('#review').check()
    get('#unit').select_option('F')
    click('#closeModal')
    expect(get('[data-metric="0"]')).to_contain_text('°F')
    click('[data-level="5"]')
    click('#executeControl')
    expect(get('#selection')).to_have_text('Level 5')
    click('#controlHelp')
    get('#review').uncheck()
    get('#unit').select_option('C')
    click('#closeModal')
    page.keyboard.press('6')
    expect(get('#selection')).to_have_text('Level 6')
    click('#receipt')
    assert b'verified' in downloaded('#exportReceipts')['buffer']
    click('#closeModal')
    click('#testInputs')
    click('[data-input="fuel"][data-val="0"]')
    click('[data-input="thermostat_demand"][data-val="0"]')
    click('#demoApply')
    expect(get('#fuelSwitch')).to_have_text('Fuel A')
    expect(get('#heat')).to_have_text('1')
    expect(get('#selection')).to_have_text('Level 6')
    click('#testInputs')
    click('#resetInputs')
    click('#demoApply')
    expect(get('#fuelSwitch')).to_have_text('Fuel B')
    expect(get('#heat')).to_have_text('6')
    get('[data-switch="fuel"]').select_option('A')
    expect(get('#fuelSwitch')).to_have_text('Fuel A')
    expect(get('[data-fuel="A"]')).to_have_attribute('aria-pressed', 'true')
    click('[data-fuel="B"]')
    expect(get('#fuelSwitch')).to_have_text('Fuel A')
    click('#quickFollow')
    get('[data-switch="fuel"]').select_option('B')
    expect(get('#fuelSwitch')).to_have_text('Fuel B')
    get('[data-switch="thermostat_demand"]').select_option('off')
    expect(get('#heat')).to_have_text('1')
    get('[data-switch="thermostat_demand"]').select_option('on')
    expect(get('#heat')).to_have_text('6')
    fan_setting = get('#tune-0')
    before = fan_setting.text_content()
    for delta in (1, -1):
        click(f'[data-tune="0"][data-step="{delta}"]')
        click('#applyTune')
        expect(get('#modal')).not_to_be_visible()
        if delta > 0:
            expect(fan_setting).not_to_have_text(before)
            assert json.loads(downloaded('#quickSave')['buffer'])
    expect(fan_setting).to_have_text(before)
    click('#moreFuel')
    expect(get('[data-setting="fuel_b.fan.level_6"]')).to_be_visible()
    navigate('overview')
    for cmd, text in [('off', 'Stove off'), ('on', 'Stove starting')]:
        click(f'[data-control="{cmd}"]')
        expect(get('#modal')).not_to_be_visible()
        expect(get('#toast')).to_contain_text(text)
    navigate('telemetry')
    get('#query').fill('thermocouple')
    expect(get('#readings')).to_contain_text('thermocouple')
    click('#readRegister button')
    expect(get('#byte')).to_contain_text('0x')
    assert 'snapshot' in json.loads(downloaded('#save')['buffer'])
    navigate('flue')
    get('#flueMetric').select_option(index=1)
    assert json.loads(downloaded('#flueSave')['buffer'])
    navigate('faults')
    click('#flags')
    expect(get('#modal')).to_contain_text('fault_code')
    click('#closeModal')
    navigate('logs')
    click('[data-preset=bixcheck]')
    get('#lgName').fill('stove')
    for op in ['start', 'pause', 'resume']:
        click(f'[data-log="{op}"]')
    click('#lgInspect')
    sample = downloaded('#lgFinish')
    assert sample['name'] == 'stove.csv' and b'ash_estimate.seconds' in sample['buffer']
    expect(get('#lgState')).to_have_text('Stopped')
    click('#lgLive')
    get('#lgInput').set_input_files(dict(name='example.csv', mimeType='text/csv',
                                         buffer=b'Temp C,TC Points\n25,5\n26,6\n'))
    get('#lgMeasure').select_option('TC Points')
    expect(get('#lgStats')).to_contain_text('5.5')
    data = downloaded('#lgExport')['buffer']
    assert b'observed_utc' in data and len(data.splitlines()) >= 2
    audit = downloaded('#lgAuditDownload')
    navigate('replay')
    get('#rpInput').set_input_files(audit)
    get('#rpStep').wait_for()
    click('#rpClear')
    traffic = Path(__file__).resolve().parents[1] / 'research/live/2026-09-09-isolated-cable/initial-monitor-traffic.jsonl'
    get('#rpInput').set_input_files(traffic)
    get('#rpStep').wait_for()
    assert int(get('#rpStep').get_attribute('max')) > 10
    click('#rpBack')
    assert b'elapsed_seconds' in downloaded('#rpSave')['buffer']
    capture('recording')
    navigate('diagnostics')
    click('#diagnose')
    get('#allChecks').wait_for()
    assert 'checks' in json.loads(downloaded('#save')['buffer'])
    navigate('checkout')
    for control in ('#coGuide', '#coNext', '[data-guided=practice]', '#coPause',
                    '#coAutomatic', '[data-guided=automatic]', '#coNext', '#coFinish'):
        click(control)
    assert b'Fan Levels' in downloaded('#coSaveText')['buffer']
    click('#closeModal')
    click('#coReset')
    click('#coProceed')
    click('#coRead')
    expect(get('#coReset')).to_be_enabled()
    click('[data-check="17"]')
    get('#coAnswer').select_option('yes')
    click('[data-grade="manual"]')
    expect(get('#modal')).not_to_be_visible()
    click('#coDemo')
    click('#coProceed')
    expect(get('#modal')).not_to_be_visible()
    expect(get('#view')).to_contain_text('45 of 45')
    assert json.loads(downloaded('#coExport')['buffer'])['counts']['executed'] == 45
    capture('completed-checkout')
    click('#coReset')
    click('#coProceed')
    expect(get('#coReset')).to_be_disabled()
    navigate('settings')
    click('[data-bank=A]')
    original = downloaded('#cfg-backup')
    fan = get('[data-setting="fuel_a.fan.level_1"]')
    expect(fan).to_have_value('70')
    fan.fill('71')
    click('#cfg-review')
    apply_setting()
    expect(fan).to_have_value('71')
    navigate('calibration')
    get('#cfg-setup [name="altitude"]').select_option(index=1)
    click('#cfg-calculate')
    assert 'fuel_a' in json.loads(downloaded('#cfg-calc-save')['buffer'])
    navigate('backups')
    report = downloaded('#cfg-export')
    get('#cfg-report-file').set_input_files(report)
    click('#cfg-compare')
    expect(get('#cfg-comparison')).not_to_be_empty()
    get('#cfg-source').set_input_files(original)
    click('#cfg-restore')
    apply_setting()
    navigate('settings')
    expect(fan).to_have_value('70')
    click('#source')
    click('#disconnect')
    get('#choose').wait_for()
    click('#choose')
    for profile in ('2.02', '2.70', '2.71', '2.06'):
        get('#connectForm [name=profile]').select_option(profile)
        click('#doConnect')
        expect(get('.hero-caption')).to_contain_text(profile)
        for direction, level in [('up', 5), ('down', 4)]:
            click(f'[data-control="{direction}"]')
            expect(get('#heat')).to_have_text(str(level))
        if profile != '2.06':
            click('#source')
    print('Simulated workflows, exports and recorded traffic passed', flush=True)
    page.set_viewport_size({'width': 1165, 'height': 747})
    capture('overview-laptop')
    page.set_viewport_size({'width': 390, 'height': 844})
    click('#testInputs')
    click('[data-input="door_open"][data-val="1"]')
    click('#demoApply')
    expect(get('#ownerAlert')).to_contain_text('Firebox door open')
    expect(get('[data-control="up"]')).to_be_disabled()
    expect(get('[data-control="off"]')).to_be_enabled()
    capture('door-warning')
    click('#testInputs')
    click('#resetInputs')
    click('#demoApply')
    expect(get('[data-control="up"]')).to_be_enabled()
    click('[data-level="8"]')
    expect(get('#heat')).to_have_text('8')
    expect(get('[data-control="up"]')).to_be_disabled()
    click('[data-level="4"]')
    expect(get('#heat')).to_have_text('4')
    for name in ['overview', *routes]:
        navigate(name)
        capture(name + '-mobile')


def main():
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screens', type=Path, help='Optional output folder for screenshots')
    args = parser.parse_args()
    if args.screens:
        args.screens.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, Workspace(Path(tmp), simulate=True) as app, create_server(app) as server, sync_playwright() as p:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors = []
        try:
            browser = p.chromium.launch(executable_path=shutil.which('chromium'), headless=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 910}, accept_downloads=True)
            page.set_default_timeout(4800)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
            page.goto(server.url)
            try:
                check(page, args.screens)
            except Exception:
                print(page.locator('body').inner_text()[-480:], errors)
                if args.screens:
                    page.screenshot(path=args.screens / 'problem.png')
                raise
            if errors:
                raise AssertionError(errors)
            browser.close()
        finally:
            server.shutdown()
            thread.join()
    print("GUI checks passed")


if __name__ == '__main__':
    main()
