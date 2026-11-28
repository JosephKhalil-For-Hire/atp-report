from datetime import datetime

import pytest

from atpreport.cli import main
from atpreport.drift import find_drift
from atpreport.evaluate import evaluate
from atpreport.report_html import ReportData, limit_text, render_html
from atpreport.report_pdf import render_pdf
from atpreport.summary import results_digest

from conftest import full_unit


def data_for(procedure, rows, summary=""):
    units = evaluate(rows, procedure)
    return ReportData(procedure, units, find_drift(units, procedure), datetime(2026, 1, 6, 10, 0), "0.1.0", summary)


def test_limit_text():
    assert limit_text(1, 2) == "1 to 2"
    assert limit_text(None, 2) == "≤ 2"
    assert limit_text(1, None) == "≥ 1"


def test_html_has_traceability_and_results(procedure):
    rows = full_unit("SN1", 0, operator="Ana", station="ST-3", software="9.9") + full_unit("SN2", 10, leak=11)
    html = render_html(data_for(procedure, rows))
    for text in ("Serial SN1", "Ana", "ST-3", "9.9", "2026-01-05 09:00", "Widget ATP rev A", "not logged"):
        assert text in html
    assert html.count("class='st FAIL'") >= 2  # the leakage cell and the unit badge
    assert "No step is trending toward a limit." in html


def test_html_escapes_input(procedure):
    rows = full_unit("<script>alert(1)</script>", 0)
    html = render_html(data_for(procedure, rows))
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_html_has_no_external_assets(procedure):
    html = render_html(data_for(procedure, full_unit("SN1", 0)))
    assert "http://" not in html and "https://" not in html


def test_ai_summary_is_labeled(procedure):
    html = render_html(data_for(procedure, full_unit("SN1", 0), summary="All good."))
    assert "All good." in html and "AI-written summary" in html


def test_drift_section_has_chart(procedure):
    rows = [r for i, leak in enumerate([2, 3, 4, 5, 6, 7]) for r in full_unit(f"SN{i}", i * 10, leak=leak)]
    html = render_html(data_for(procedure, rows))
    assert "<svg" in html and "trending toward the high limit" in html


def test_pdf_is_written(procedure, tmp_path):
    out = tmp_path / "r.pdf"
    render_pdf(data_for(procedure, full_unit("SN1", 0) + full_unit("SN2", 10, gain=3), summary="Short."), out)
    assert out.read_bytes()[:5] == b"%PDF-" and out.stat().st_size > 1500


def test_digest_holds_only_computed_results(procedure):
    units = evaluate(full_unit("SN1", 0, leak=11, operator="Ana"), procedure)
    digest = results_digest(procedure, units, [])
    assert digest["units_passed"] == 0
    assert digest["failures"][0]["step"] == "2"
    assert "Ana" not in str(digest)  # people's names never leave the machine


def test_cli_exit_codes_and_outputs(examples, tmp_path, capsys):
    html, pdf = tmp_path / "r.html", tmp_path / "r.pdf"
    code = main([str(examples / "bench-log.csv"), "--limits", str(examples / "limits.yaml"), "--html", str(html), "--pdf", str(pdf)])
    assert code == 1  # the sample has one failing unit on purpose
    out = capsys.readouterr().out
    assert "8 units, 7 passed, 1 failed, 1 drift warning(s)" in out
    assert "FAIL PM12-0007: 4.1 FAIL" in out
    assert html.exists() and pdf.exists()


def test_cli_all_pass_returns_zero(procedure, tmp_path):
    log = tmp_path / "log.csv"
    log.write_text("serial,step,value,units,timestamp\nSN1,1,5,V,2026-01-05T09:00:00\n", encoding="utf-8")
    limits = tmp_path / "l.yaml"
    limits.write_text('steps: [{id: "1", name: V, units: V, low: 4.9, high: 5.1}]\n', encoding="utf-8")
    assert main([str(log), "--limits", str(limits)]) == 0


def test_cli_bad_input_returns_two(tmp_path, capsys):
    limits = tmp_path / "l.yaml"
    limits.write_text("steps: []\n", encoding="utf-8")
    assert main([str(tmp_path / "missing.csv"), "--limits", str(limits)]) == 2
    assert "error:" in capsys.readouterr().err


def test_cli_ai_summary_without_package_still_writes_report(examples, tmp_path, monkeypatch, capsys):
    import builtins

    real_import = builtins.__import__

    def no_anthropic(name, *args, **kwargs):
        if name == "anthropic":
            raise ImportError("blocked for the test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_anthropic)
    html = tmp_path / "r.html"
    main([str(examples / "bench-log.csv"), "--limits", str(examples / "limits.yaml"), "--html", str(html), "--ai-summary"])
    assert html.exists()
    assert "no AI summary" in capsys.readouterr().err


@pytest.mark.parametrize("log", ["bench-log.csv", "bench-log.json"])
def test_csv_and_json_give_same_result(examples, log, capsys):
    main([str(examples / log), "--limits", str(examples / "limits.yaml")])
    assert "7 passed, 1 failed" in capsys.readouterr().out
