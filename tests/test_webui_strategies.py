VALID_SOURCE = '''
NAME = "Test strategy"
DESCRIPTION = "does nothing"
PARAMS = [{"name": "n", "label": "N", "type": "int", "default": 1}]

def create(params, month):
    return None
'''


class TestStrategyCrud:
    def test_write_read_list_delete(self, client):
        saved = client.put("/api/strategies/test_strat.py", json={"source": VALID_SOURCE}).json()
        assert saved["name"] == "Test strategy"
        assert saved["params"][0]["name"] == "n"

        listed = client.get("/api/strategies").json()
        assert [s["filename"] for s in listed] == ["test_strat.py"]

        read = client.get("/api/strategies/test_strat.py").json()
        assert read["source"] == VALID_SOURCE

        assert client.delete("/api/strategies/test_strat.py").json() == {"deleted": "test_strat.py"}
        assert client.get("/api/strategies").json() == []

    def test_invalid_source_saves_with_error(self, client):
        # Work in progress is allowed: the file saves, the error rides along.
        saved = client.put("/api/strategies/broken.py", json={"source": "NAME ="}).json()
        assert "SyntaxError" in saved["error"]
        assert client.get("/api/strategies").json()[0]["filename"] == "broken.py"

    def test_missing_contract_attrs_reported(self, client):
        saved = client.put("/api/strategies/partial.py", json={"source": "NAME = 'x'"}).json()
        assert "must define" in saved["error"]

    def test_path_escape_rejected(self, client):
        assert client.get("/api/strategies/..%2Fetc.py").status_code in (400, 404)
        assert client.put("/api/strategies/no.txt", json={"source": ""}).status_code == 400

    def test_read_missing_404(self, client):
        assert client.get("/api/strategies/nope.py").status_code == 404
