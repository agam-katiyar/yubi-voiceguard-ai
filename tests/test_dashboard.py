from pathlib import Path

from streamlit.testing.v1 import AppTest

from scripts.runtime import envelope, server
from test_contract import trace
from test_temporal import P


def test_console_views_use_live_api(tmp_path, monkeypatch):
    with server(tmp_path / "console.sqlite") as (client, creds):
        client.post(
            "/v1/audits", json=envelope(trace(P).model_dump(mode="json"), creds["collector_key"])
        ).raise_for_status()
        monkeypatch.setenv("VG_API_URL", str(client.base_url))
        monkeypatch.setenv("VG_API_TOKEN", creds["token"])
        app = AppTest.from_file(str(Path("dashboard/app.py")), default_timeout=12).run()
        assert not app.exception and app.metric[0].value == "1"
        app.radio[0].set_value("Audit explorer").run()
        assert not app.exception and app.selectbox[-1].label == "Inspect audit"
        assert any("identity.protected" in item.value for item in app.markdown)
        app.radio[0].set_value("Policy register").run()
        assert not app.exception and len(app.dataframe) == 1
