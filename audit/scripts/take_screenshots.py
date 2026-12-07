"""
audit/scripts/take_screenshots.py

Captures Playwright screenshots of frontend UI:
1. Desktop (1280x800):
   - 01_desktop_empty.png
   - 02_desktop_file_selected.png
   - 03_desktop_loading.png
   - 04_desktop_result_genuine.png
   - 05_desktop_result_tampered.png
   - 06_desktop_error_upload.png
   - 07_desktop_offline_validator.png
2. Tablet (768x1024):
   - 08_tablet_result.png
3. Mobile (390x844):
   - 09_mobile_empty.png
   - 10_mobile_result.png

Saves screenshots to audit/screenshots/*.png
"""

import os
import sys
import time
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:8000"
SCREENSHOT_DIR = Path("audit/screenshots")
FIXTURES_DIR = Path("audit/fixtures")

def main():
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    g_file = str((FIXTURES_DIR / "G01_certificate.pdf").resolve())
    t_file = str((FIXTURES_DIR / "T03_pixel_edit_mark_inconsistent_total.png").resolve())
    x_file = str((FIXTURES_DIR / "X03_renamed_text.pdf").resolve())

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # -------------------------------------------------------------
        # DESKTOP (1280x800)
        # -------------------------------------------------------------
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        print("[Desktop] Navigating to", BASE_URL)
        page.goto(BASE_URL)
        page.wait_for_selector("#primary-dropzone", state="visible")
        time.sleep(1)

        # 1. Desktop Empty
        page.screenshot(path=str(SCREENSHOT_DIR / "01_desktop_empty.png"), full_page=True)
        print("  -> Saved 01_desktop_empty.png")

        # 2. Desktop File Selected
        page.set_input_files("#file-input", g_file)
        time.sleep(0.5)
        page.screenshot(path=str(SCREENSHOT_DIR / "02_desktop_file_selected.png"), full_page=False)
        print("  -> Saved 02_desktop_file_selected.png")

        # 3. Desktop Submit & Loading
        page.click("#verify-btn")
        try:
            page.wait_for_selector("#loader", state="visible", timeout=2000)
            page.screenshot(path=str(SCREENSHOT_DIR / "03_desktop_loading.png"), full_page=False)
            print("  -> Saved 03_desktop_loading.png")
        except Exception as e:
            print("  -> Loading state transitioned too fast to capture:", e)

        # Wait for results
        page.wait_for_selector("#results-section", state="visible", timeout=30000)
        time.sleep(1.5)
        page.screenshot(path=str(SCREENSHOT_DIR / "04_desktop_result_genuine.png"), full_page=True)
        print("  -> Saved 04_desktop_result_genuine.png")

        # 4. Tampered Result
        page.goto(BASE_URL)
        page.wait_for_selector("#primary-dropzone", state="visible")
        page.set_input_files("#file-input", t_file)
        page.click("#verify-btn")
        page.wait_for_selector("#results-section", state="visible", timeout=30000)
        time.sleep(1.5)
        page.screenshot(path=str(SCREENSHOT_DIR / "05_desktop_result_tampered.png"), full_page=True)
        print("  -> Saved 05_desktop_result_tampered.png")

        # 5. Error View
        page.goto(BASE_URL)
        page.wait_for_selector("#primary-dropzone", state="visible")
        page.set_input_files("#file-input", x_file)
        page.click("#verify-btn")
        # Wait for upload-error-box to show content
        time.sleep(2)
        page.screenshot(path=str(SCREENSHOT_DIR / "06_desktop_error_upload.png"), full_page=True)
        print("  -> Saved 06_desktop_error_upload.png")

        # 6. Offline Validator tab / section
        page.goto(BASE_URL)
        val_box = page.query_selector("#passport-dropzone")
        if val_box:
            val_box.scroll_into_view_if_needed()
            time.sleep(0.5)
            page.screenshot(path=str(SCREENSHOT_DIR / "07_desktop_offline_validator.png"), full_page=False)
            print("  -> Saved 07_desktop_offline_validator.png")

        context.close()

        # -------------------------------------------------------------
        # TABLET (768x1024)
        # -------------------------------------------------------------
        print("\n[Tablet] Viewport 768x1024")
        context_tab = browser.new_context(viewport={"width": 768, "height": 1024})
        page_tab = context_tab.new_page()
        page_tab.goto(BASE_URL)
        page_tab.wait_for_selector("#primary-dropzone", state="visible")
        page_tab.set_input_files("#file-input", g_file)
        page_tab.click("#verify-btn")
        page_tab.wait_for_selector("#results-section", state="visible", timeout=30000)
        time.sleep(1.5)
        page_tab.screenshot(path=str(SCREENSHOT_DIR / "08_tablet_result.png"), full_page=True)
        print("  -> Saved 08_tablet_result.png")
        context_tab.close()

        # -------------------------------------------------------------
        # MOBILE (390x844 - iPhone 12/13/14)
        # -------------------------------------------------------------
        print("\n[Mobile] Viewport 390x844")
        context_mob = browser.new_context(viewport={"width": 390, "height": 844})
        page_mob = context_mob.new_page()
        page_mob.goto(BASE_URL)
        page_mob.wait_for_selector("#primary-dropzone", state="visible")
        time.sleep(0.5)
        page_mob.screenshot(path=str(SCREENSHOT_DIR / "09_mobile_empty.png"), full_page=True)
        print("  -> Saved 09_mobile_empty.png")

        page_mob.set_input_files("#file-input", g_file)
        page_mob.click("#verify-btn")
        page_mob.wait_for_selector("#results-section", state="visible", timeout=30000)
        time.sleep(1.5)
        page_mob.screenshot(path=str(SCREENSHOT_DIR / "10_mobile_result.png"), full_page=True)
        print("  -> Saved 10_mobile_result.png")
        context_mob.close()

        browser.close()

    print("\n[DONE] All Playwright screenshots generated in audit/screenshots/")

if __name__ == "__main__":
    main()
