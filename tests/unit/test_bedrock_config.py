import pytest

from app_inspect.services.config import load_config as load_inspect
from app_batch.services.config import load_config as load_batch


@pytest.mark.parametrize(
    "module,loader",
    [
        ("app_inspect.services.config", load_inspect),
        ("app_batch.services.config", load_batch),
    ],
)
@pytest.mark.parametrize("mode", ["bedrock", "bedrock_guided"])
def test_bedrock_modes_do_not_load_openai_secret(
    mocker, monkeypatch, module, loader, mode
):
    monkeypatch.setenv("DETECTION_MODE", mode)

    mocker.patch(
        f"{module}.get_parameter_by_name",
        return_value="dummy",
    )
    get_secret = mocker.patch(
        f"{module}.get_secret",
        return_value="dummy",
    )

    cfg = loader("T_TEST")

    assert cfg.detection_mode == mode
    assert cfg.openai_api_key == ""
    assert not any(
        call.args[0] == "OPENAI_API_KEY_PARAM_NAME"
        for call in get_secret.call_args_list
    )