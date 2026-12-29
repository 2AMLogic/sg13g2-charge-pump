"""``harness.waveform``: reading a ``tran`` statement, the control lines that
export node voltages, and reading the file back. No PDK, no ngspice.
"""

import pytest

from harness import waveform


def rows(times, *vectors):
    """The ``(scale, value)`` column pairs ``wrdata`` writes for ``time``
    and each vector."""
    return "\n".join(
        "  ".join(f"{value:.10e}" for value in [t, t] + [x for v in vectors for x in (t, v[i])])
        for i, t in enumerate(times)
    ) + "\n"


class TestTransient:
    def test_none_when_the_testbench_has_no_tran(self):
        assert waveform.transient(["op", "ac lin 1 1meg 1meg"]) is None

    def test_an_unknown_command_is_not_taken_for_no_transient(self):
        with pytest.raises(waveform.WaveformError, match="may run a transient"):
            waveform.transient(["tr 1n 10u"])

    @pytest.mark.parametrize("statement, expected", [
        ("tran 1n 10u", (1e-9, 1e-5, 0.0)),
        ("TRAN 10n 2.5meg 1u 50n uic", (1e-8, 2.5e6, 1e-6)),
        ("tran 0.5e-6 1e-3", (5e-7, 1e-3, 0.0)),
    ])
    def test_times_with_suffixes(self, statement, expected):
        tran = waveform.transient(["op", statement])
        assert (tran.tstep_s, tran.tstop_s, tran.tstart_s) == pytest.approx(expected)

    @pytest.mark.parametrize("analyses, match", [
        (["tran 1n 10u", "tran 1n 20u"], "2 tran analyses"),
        (["tran 1n"], "no planned stop time"),
        (["tran 1n ten"], "cannot read 'ten'"),
        (["tran 1n 0"], "positive"),
    ])
    def test_what_cannot_be_scored_is_refused(self, analyses, match):
        with pytest.raises(waveform.WaveformError, match=match):
            waveform.transient(analyses)


class TestExport:
    def test_selects_the_transient_plot_and_writes_time_then_nodes(self, tmp_path):
        lines = waveform.export_lines(tmp_path / "tt.wave", ["ng", "xn.gi"])
        assert lines[0] == "setplot tran1"
        assert lines[1] == f"wrdata {tmp_path / 'tt.wave'} time v(ng) v(xn.gi)"

    def test_no_nodes_still_writes_the_time_vector(self, tmp_path):
        assert waveform.export_lines("rel.wave", [])[1] == "wrdata rel.wave time"

    def test_a_path_wrdata_cannot_write_is_refused(self, tmp_path):
        with pytest.raises(waveform.WaveformError, match="whitespace"):
            waveform.export_lines(tmp_path / "sp ace" / "w", ["a"])


class TestRead:
    def test_time_and_each_node_come_back_as_written(self, tmp_path):
        path = tmp_path / "w"
        path.write_text(rows([0.0, 1e-9, 5e-9], [0.0, 3.6, 0.0], [0.0, 0.1, 0.2]))
        time, voltages = waveform.read(path, ["ng", "out"])
        assert time == [0.0, 1e-9, 5e-9]
        assert voltages == {"ng": [0.0, 3.6, 0.0], "out": [0.0, 0.1, 0.2]}

    @pytest.mark.parametrize("text, match", [
        ("", "no samples"),
        ("0 0 1\n", "expected 6 columns"),
        ("0 0 1 1 2 2\n0 0 1 1 2\n", "expected 6 columns"),
        ("0 0 1 1 2 2\n0 5 1 1 2 2\n", "scale column disagrees"),
        ("0 0 x 1 2 2\n", "not a row of numbers"),
    ])
    def test_what_is_not_the_exported_shape_is_refused(self, tmp_path, text, match):
        path = tmp_path / "w"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(waveform.WaveformError, match=match):
            waveform.read(path, ["a", "b"])

    def test_binary_garbage_is_refused(self, tmp_path):
        path = tmp_path / "w"
        path.write_bytes(b"\xff\xfe\x00\x01")
        with pytest.raises(waveform.WaveformError, match="cannot read waveform"):
            waveform.read(path, ["a"])

    def test_a_missing_file_is_refused(self, tmp_path):
        with pytest.raises(waveform.WaveformError, match="cannot read waveform"):
            waveform.read(tmp_path / "absent", ["a"])


def test_upper_case_exponent_and_suffix():
    assert waveform.transient(["TRAN 10N 100N"]).tstop_s == pytest.approx(100e-9)
    assert waveform.number("1E-6") == pytest.approx(1e-6)
    assert waveform.number("2MEG") == pytest.approx(2e6)


def test_exported_time_vector_must_match_its_scale(tmp_path):
    path = tmp_path / "w"
    path.write_text("0 20 0 3\n1e-7 20 1e-7 3\n")
    with pytest.raises(waveform.WaveformError, match="disagrees"):
        waveform.read(path, ["a"])
