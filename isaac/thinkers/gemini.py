from typing import Optional

from google import genai
from google.genai import types

import isaac.constants as c
import isaac.globals as glb
from isaac.thinkers import ThinkerConfig, ThinkerInterface, ThoughtOptions
from isaac.thinkers.utils import update_token_cost


class GeminiThinker(ThinkerInterface):
    def __init__(self, config: ThinkerConfig):
        super().__init__(config)
        self.client = genai.Client(api_key=self.config.api_key)

    @staticmethod
    def fetch_models(api_key: str) -> list[str]:
        client = genai.Client(api_key=api_key)
        models = []
        for model in client.models.list():
            actions = (
                getattr(model, "supported_actions", None)
                or getattr(model, "supported_generation_methods", None)
                or []
            )
            if any(
                c.GMNI_ACTION_GENERATE_CONTENT in str(action).lower()
                for action in actions
            ):
                name = (
                    model.name.split("/")[-1]
                    if model.name
                    else model.base_model_id
                )
                if name.startswith(c.GMNI_CHAT_PREFIXES) and not name.endswith(
                    c.GMNI_EXCLUDED_SUFFIXES
                ):
                    models.append(name)
        return sorted(models)

    def think(
        self, query: str, options: Optional[ThoughtOptions] = None
    ) -> str:
        past_exchanges = (
            options.history
            if options and options.history is not None
            else glb.past_exchanges
        )
        contents = []
        for user_msg, assistant_msg in past_exchanges:
            contents.append(
                types.Content(
                    role=c.GMNI_ROLE_USER,
                    parts=[types.Part.from_text(text=user_msg)],
                )
            )
            contents.append(
                types.Content(
                    role=c.GMNI_ROLE_MODEL,
                    parts=[types.Part.from_text(text=assistant_msg)],
                )
            )
        contents.append(
            types.Content(
                role=c.GMNI_ROLE_USER,
                parts=[types.Part.from_text(text=query)],
            )
        )
        system_instruction = (
            options.system_message
            if options and options.system_message is not None
            else self.config.system_message
        )
        config = (
            types.GenerateContentConfig(system_instruction=system_instruction)
            if system_instruction
            else None
        )
        try:
            response = self.client.models.generate_content(
                model=self.config.model,
                contents=contents,
                config=config,
            )
            if response.usage_metadata:
                update_token_cost(
                    response.usage_metadata.prompt_token_count or 0,
                    response.usage_metadata.candidates_token_count or 0,
                )
            return response.text or ""
        except Exception as e:
            return str(e) or c.MSG_LANG_MODEL_ERROR
