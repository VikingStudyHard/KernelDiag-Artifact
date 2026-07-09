from dynaconf import Dynaconf

settings = Dynaconf(
    settings_files=['data/settings.toml', '.secrets.toml'],

)