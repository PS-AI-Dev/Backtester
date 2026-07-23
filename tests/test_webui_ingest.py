from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"

OPTION_DAY_CSV = (
    "Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest\n"
    "NIFTY07APR2622500CE.NFO,02/04/2026,10:15:59,150.0,151.0,149.0,150.5,75,1000\n"
)

# BANKNIFTY-level prices under a NIFTY-labeled symbol column: assignment must
# follow the price level (anchored on the store), not either label.
MISLABELED_TXT = (
    "NIFTY,20260402,09:16,51110,51120,51100,51115,0,0\n"
    "NIFTY,20260402,09:15,51100,51110,51090,51105,0,0\n"
)


class TestUpload:
    def test_option_day_csv_lands_in_store(self, client, ui_env):
        report = client.post(
            "/api/ingest/upload",
            files=[("files", ("GFDLNFO_02042026_index_options_NIFTY.csv", OPTION_DAY_CSV))],
        ).json()
        assert report[0]["kind"] == "option_ticks"
        assert report[0]["rows"] == 1
        assert (
            ui_env.store / "option_ticks" / "year=2026" / "month=04" / "20260402_NIFTY.parquet"
        ).exists()
        day = client.get("/api/data/day", params={"symbol": "NIFTY", "on": "2026-04-02"}).json()
        assert day["contracts"][0]["strike"] == 22500.0

    def test_index_txt_symbol_assigned_by_price_level(self, client, ui_env):
        # The store's NIFTY anchor is ~22.8k; 51k is nothing like it, so this
        # file must NOT be ingested as NIFTY despite its content label...
        report = client.post(
            "/api/ingest/upload",
            files=[("files", ("2026 APR BNF.txt", MISLABELED_TXT))],
        ).json()
        # ...and with no BANKNIFTY anchor in the store either, refusing to
        # guess is the correct outcome.
        assert "refusing to guess" in report[0]["error"]

    def test_index_txt_matching_store_level_ingests(self, client, ui_env):
        nifty_level_txt = (
            "BANKNIFTY,20260403,09:16,22910,22920,22900,22915,0,0\n"
            "BANKNIFTY,20260403,09:15,22900,22910,22890,22905,0,0\n"
        )
        report = client.post(
            "/api/ingest/upload",
            files=[("files", ("2026 APR NIFTY.txt", nifty_level_txt))],
        ).json()
        assert report[0] == {
            "file": "2026 APR NIFTY.txt", "kind": "index_bars", "symbol": "NIFTY", "rows": 2,
        }

    def test_unrecognized_file_reports_error(self, client):
        report = client.post(
            "/api/ingest/upload", files=[("files", ("mystery.dat", "??"))]
        ).json()
        assert "unrecognized filename" in report[0]["error"]


class TestRescan:
    def test_ingests_archive_files_missing_from_store(self, client, ui_env):
        day_dir = ui_env.options_root / "sorted_data(2026)" / "index_options" / "NIFTY"
        day_dir.mkdir(parents=True)
        (day_dir / "GFDLNFO_06042026_index_options_NIFTY.csv").write_text(
            "Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest\n"
            "NIFTY07APR2622500CE.NFO,06/04/2026,10:15:59,150.0,151.0,149.0,150.5,75,1000\n"
        )
        report = client.post("/api/ingest/rescan").json()
        assert report["option_files_ingested"] == 1
        assert report["errors"] == []
        assert (
            ui_env.store / "option_ticks" / "year=2026" / "month=04" / "20260406_NIFTY.parquet"
        ).exists()

    def test_rescan_skips_days_already_in_store(self, client, ui_env):
        report = client.post("/api/ingest/rescan").json()
        assert report["option_files_ingested"] == 0
