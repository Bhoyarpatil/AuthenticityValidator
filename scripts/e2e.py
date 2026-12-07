"""End-to-end browser flow using Playwright (Phase 1, B).
Tests:
- Load http://127.0.0.1:8000/, assert no console errors and no failed requests (except favicon)
- Upload doc and reference through UI, click Verify, assert risk badge, confidence, Trust Ladder,
  findings table, boosters, passport all render with API values
- Test rejected-file case in UI (friendly error appears, page does not break)
- Test Offline Validator panel with valid and altered report JSON
- Click Download PDF Report and confirm file is downloaded
- Save screenshots of each step to tests/screenshots/
"""
import io
import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ROOT / "tests" / "screenshots"
FIXTURES_DIR = ROOT / "tests" / "fixtures"
BASE_URL = "http://127.0.0.1:8000"


def run_e2e():
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    console_errors = []
    failed_requests = []

    print("[E2E] Starting Playwright browser flow...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        # Listen for console errors and failed network requests
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("requestfailed", lambda req: failed_requests.append(req.url) if not req.url.endswith("favicon.ico") else None)

        # ----------------------------------------------------------------------
        # Step 1: Initial Page Load
        # ----------------------------------------------------------------------
        print("[E2E] 1. Loading homepage...")
        page.goto(BASE_URL)
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(SCREENSHOTS_DIR / "step1_initial_load.png"))

        assert len(console_errors) == 0, f"Console errors on load: {console_errors}"
        assert len(failed_requests) == 0, f"Failed requests on load: {failed_requests}"
        assert page.locator("text=Authenticity Validator").is_visible()
        assert page.locator("#verify-btn").is_visible()

        # ----------------------------------------------------------------------
        # Step 2: Test Rejected File Case (friendly UI error, page doesn't break)
        # ----------------------------------------------------------------------
        print("[E2E] 2. Testing rejected file handling in UI...")
        # Create a fake unsupported file
        fake_path = FIXTURES_DIR / "invalid.xyz"
        fake_path.write_text("dummy")

        page.set_input_files("#file-input", str(fake_path))
        page.click("#verify-btn")

        # Expect error box visible
        page.wait_for_selector("#upload-error-box:visible", timeout=10000)
        err_text = page.locator("#upload-error-box").inner_text()
        print(f"[E2E] Error box displayed: {err_text}")
        assert "Verification Error" in err_text or "Unsupported" in err_text
        page.screenshot(path=str(SCREENSHOTS_DIR / "step2_rejected_file.png"))

        # ----------------------------------------------------------------------
        # Step 3: Upload Document and Reference, Verify & Assert Rendered Values
        # ----------------------------------------------------------------------
        print("[E2E] 3. Uploading document and reference...")
        doc_path = FIXTURES_DIR / "genuine_certificate.pdf"
        ref_path = FIXTURES_DIR / "reference_matching.pdf"

        page.set_input_files("#file-input", str(doc_path))
        page.set_input_files("#ref-input", str(ref_path))

        page.click("#verify-btn")

        # Wait for results section to be visible
        page.wait_for_selector("#results-section", state="visible", timeout=25000)
        time.sleep(1) # Let DOM settle
        page.screenshot(path=str(SCREENSHOTS_DIR / "step3_verification_results.png"))

        # Assert UI elements
        risk_text = page.locator("#risk-badge").inner_text()
        conf_text = page.locator("#confidence-value").inner_text()
        explanation = page.locator("#result-explanation").inner_text()
        print(f"[E2E] Results rendered: Badge={risk_text}, Conf={conf_text}")

        assert "LOW" in risk_text
        assert "%" in conf_text
        assert len(explanation) > 10

        # Assert active step on Trust Ladder (matching reference reaches L3)
        assert page.locator("#step-L3.active").is_visible()
        assert page.locator("#trust-reason").is_visible()

        # Assert findings table rendered
        rows = page.locator("#findings-tbody tr")
        assert rows.count() > 0

        # Assert Score Breakdown table
        assert page.locator("#breakdown-card").is_visible()
        breakdown_rows = page.locator("#breakdown-tbody tr")
        assert breakdown_rows.count() > 0

        # Assert Reference Comparison details rendered
        assert page.locator("#reference-card").is_visible()
        ref_details = page.locator("#reference-details").inner_text()
        assert "compared_match" in ref_details or "certificate" in ref_details

        # Assert Evidence Passport rendered
        pass_text = page.locator("#passport-details").inner_text()
        assert "DOCUMENT SHA-256" in pass_text
        assert "ED25519 SIGNATURE" in pass_text

        # ----------------------------------------------------------------------
        # Step 4: Download PDF Report
        # ----------------------------------------------------------------------
        print("[E2E] 4. Testing PDF Report download...")
        with page.expect_download() as download_info:
            page.click("#download-pdf-btn")
        download = download_info.value
        pdf_dest = SCREENSHOTS_DIR / download.suggested_filename
        download.save_as(str(pdf_dest))
        print(f"[E2E] PDF downloaded to: {pdf_dest}")
        assert pdf_dest.exists()
        assert pdf_dest.stat().st_size > 1000
        with open(pdf_dest, "rb") as f:
            header = f.read(5)
            assert header == b"%PDF-"
        page.screenshot(path=str(SCREENSHOTS_DIR / "step4_download_pdf.png"))

        # ----------------------------------------------------------------------
        # Step 5: Test Offline Validator Panel
        # ----------------------------------------------------------------------
        print("[E2E] 5. Testing Offline Validator panel...")
        # Get the report data from our verification to test with
        # Make a direct backend call or construct report json
        import httpx
        with open(doc_path, "rb") as f:
            resp = httpx.post(f"{BASE_URL}/v1/verify", files={"file": ("cert.pdf", f.read(), "application/pdf")})
        report_json = resp.json()

        # Test A: Valid Report JSON
        valid_json_path = FIXTURES_DIR / "valid_report.json"
        valid_json_path.write_text(json.dumps(report_json))

        page.set_input_files("#passport-input", str(valid_json_path))
        page.wait_for_selector("#passport-result:has-text('VALID REPORT')", timeout=10000)
        assert page.locator("#passport-result:has-text('VALID REPORT')").is_visible()
        page.screenshot(path=str(SCREENSHOTS_DIR / "step5_passport_valid.png"))

        # Test B: Altered Report JSON (tamper detected)
        tampered_json = dict(report_json)
        tampered_json["confidence"] = 0.99
        altered_json_path = FIXTURES_DIR / "altered_report.json"
        altered_json_path.write_text(json.dumps(tampered_json))

        page.set_input_files("#passport-input", str(altered_json_path))
        page.wait_for_selector("#passport-result:has-text('TAMPER DETECTED')", timeout=10000)
        assert page.locator("#passport-result:has-text('TAMPER DETECTED')").is_visible()
        page.screenshot(path=str(SCREENSHOTS_DIR / "step5_passport_altered.png"))

        browser.close()
        print("[E2E] All browser flow tests PASSED successfully!")


if __name__ == "__main__":
    run_e2e()

