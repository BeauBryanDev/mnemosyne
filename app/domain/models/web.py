from pydantic import BaseModel, ConfigDict


class WebSource(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str
    url: str


class WebAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str
    sources: list[WebSource] = []
