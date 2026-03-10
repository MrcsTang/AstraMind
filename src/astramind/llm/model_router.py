from astramind.config.settings import get_settings


def resolve_model(agent_name: str) -> str:
    settings = get_settings()
    mapping = {
        "A1": settings.a1_model,
        "A2": settings.a2_model,
        "A3": settings.a3_model,
        "A4": settings.a4_model,
        "A5": settings.a5_model,
        "A6": settings.a6_model,
    }
    configured = mapping.get(agent_name)
    return configured or settings.openrouter_default_model
