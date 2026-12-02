"""Run: py tests/test_campus_atlas.py <built HTML> <Chromium browser executable>."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def check(html: Path, browser_path: Path) -> None:
    """Exercise the local artifact offline in WebGL and fallback modes; fail on JS errors."""
    with sync_playwright() as pw:
        for fallback in (False, True):
            browser = pw.chromium.launch(executable_path=str(browser_path), args=(['--disable-webgl'] if fallback else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']))
            page = browser.new_page(offline=True, reduced_motion='reduce')
            errors: list[str] = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(html.resolve().as_uri())
            page.wait_for_selector('.flat-map' if fallback else '#world canvas')
            page.wait_for_function("!document.querySelector('#mode').textContent.includes('Opening')")
            assert page.locator('#play').inner_text() == 'Play'
            page.locator('#variant').select_option('1')
            for _ in range(7):
                page.locator('#next').click()
            assert 'MF4' in page.locator('#inspector').inner_text()
            page.get_by_role('button', name='Inspect receiver').click()
            assert 'UDP MF4 converter' in page.locator('#inspector h2').first.inner_text()
            page.locator('#xray').click()
            assert 'Inside a worker' in page.locator('#inspector').inner_text()
            for i in range(5):
                page.locator('#scenario').select_option(str(i))
                assert page.locator('#seek').input_value() == '1'
                page.locator('#next').click()
            page.locator('#sources').click()
            page.get_by_role('searchbox').fill('hyperlink_validation_store')
            assert page.locator('.results li').count() == 1
            page.keyboard.press('Escape')
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            browser.close()


if __name__ == '__main__':
    check(Path(sys.argv[1]), Path(sys.argv[2]))
