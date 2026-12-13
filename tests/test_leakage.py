"""TV2 - Kiểm thử tiền xử lý trên dữ liệu thật trong data/.
Chạy từ thư mục gốc repo:   python tests/test_leakage.py      (hoặc: pytest tests/)

Ý tưởng: bộ kiểm tra rò rỉ phải ĐẠT với code của nhóm và phải KHÔNG ĐẠT khi ta cố tình cài
các lỗi rò rỉ hay gặp. Nếu không bắt được lỗi cài sẵn thì bộ kiểm tra vô dụng."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import preprocess as pp  # noqa: E402

CLEAN, CAPS = pp.prepare()
PASS_KEYS = ["future_perturbation_test", "identical_to_target_test", "split_order_test"]


def _check(mode, h):
    fc = pp.forecast_for(mode, h)
    feat = pp.drop_incomplete(pp.build_features(CLEAN, h, CAPS, fc), {})
    return pp.leakage_checks(CLEAN, feat, pp.time_split(feat), h, CAPS, fc)


def _with_leak(make_col, h=1):
    """Thay pp.build_features bằng bản có thêm 1 cột rò rỉ, chạy kiểm tra, rồi trả lại như cũ."""
    orig = pp.build_features

    def leaky(clean, hh, caps, fc=None):
        out = orig(clean, hh, caps, fc)
        out["leak"] = make_col(clean, hh)
        return out

    pp.build_features = leaky
    try:
        return _check("A", h)["future_perturbation_test"]
    finally:
        pp.build_features = orig


def test_dat_ca_hai_cach_moc_gan_va_xa():
    for mode in ("A", "B"):
        for h in (1, pp.MAX_H[mode]):
            r = _check(mode, h)
            assert all(r[k] == "PASS" for k in PASS_KEYS), (mode, h, r)


def test_bat_loi_rolling_trung_tam():
    assert _with_leak(lambda c, h: c["pm25"].rolling(3, center=True).mean()) == "FAIL"


def test_bat_loi_noi_suy():
    assert _with_leak(lambda c, h: c["pm25"].interpolate(limit=3)) == "FAIL"


def test_bat_loi_dung_thoi_tiet_quan_sat_tuong_lai():
    # Lỗi điển hình của Cách B: dùng nhiệt độ QUAN SÁT tại t+h thay vì bản dự báo
    assert _with_leak(lambda c, h: c["temp"].shift(-h), h=24) == "FAIL"


def test_du_bao_dung_gio_dich_va_dung_ban_phat_som():
    t = pd.Timestamp("2025-01-15 03:00")
    for h, suffix in [(1, "_d1"), (18, "_d1"), (19, "_d2"), (42, "_d2")]:
        fc = pp.forecast_for("B", h)
        assert fc.attrs["suffix"] == suffix
        feat = pp.build_features(CLEAN, h, CAPS, fc)
        assert feat.loc[t, "fc_temp"] == fc.loc[t + pd.Timedelta(hours=h), "temp"]


def test_A_va_B_cung_tap_test():
    for h in (1, 24, 42):
        teA, teB = pp.load_dataset("A", h)[2], pp.load_dataset("B", h)[2]
        assert teA.index.equals(teB.index)


def test_nguong_cat_chi_hoc_tu_train():
    pert = CLEAN.copy()
    pert.loc[pert.index >= pp.VAL_START, pp.CLIP_COLS] *= 10
    assert pp.fit_clip_caps(pert, pp.VAL_START) == CAPS


def test_khi_hau_chi_tinh_tren_train():
    pert = CLEAN.copy()
    pert.loc[pert.index >= pp.VAL_START, "pm25"] *= 10
    assert pp.climatology(pert).equals(pp.climatology(CLEAN))


def test_ham_cho_tv5():
    aq = pd.read_csv(pp.DATA / "airquality_hanoi.csv").tail(200)
    wx = pd.read_csv(pp.DATA / "weather_hanoi.csv")
    wx = wx[wx["revision_status"] == "final"].tail(200)
    params = {"clip_caps": CAPS,
              "feature_columns": {"A": pp.load_dataset("A", 1)[3]}}
    X = pp.features_for_latest(aq, wx, params, "A")
    assert list(X["horizon"]) == list(range(1, pp.MAX_H["A"] + 1))
    assert X["target_time_local"].is_monotonic_increasing
    assert not X[params["feature_columns"]["A"]].isna().any().any()


if __name__ == "__main__":
    ok = True
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"DAT        {name}")
            except AssertionError as e:
                ok = False
                print(f"KHONG DAT  {name}  {e}")
    sys.exit(0 if ok else 1)
