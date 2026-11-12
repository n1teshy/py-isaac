from typing import Optional

from groq import Groq

import isaac.constants as c
import isaac.globals as glb
from isaac.thinkers import ThinkerConfig, ThinkerInterface, ThoughtOptions
from isaac.thinkers.utils import format_messages, update_token_cost


class GroqThinker(ThinkerInterface):
    def __init__(self, config: ThinkerConfig):
        super().__init__(config)
        self.client = Groq(api_key=self.config.api_key)

    @staticmethod
    def fetch_models(api_key: str) -> list[str]:
        client = Groq(api_key=api_key)
        models = []
        for model in client.models.list().data:
            if not getattr(model, c.GROQ_FLD_ACTIVE, True):
                continue
            output_modalities = getattr(
                model, c.GROQ_FLD_OUTPUT_MODALITIES, None
            )
            if output_modalities is None and getattr(
                model, "model_extra", None
            ):
                output_modalities = model.model_extra.get(
                    c.GROQ_FLD_OUTPUT_MODALITIES
                )
            if output_modalities and c.GROQ_MODALITY_TEXT in output_modalities:
                models.append(model.id)
        return sorted(models)

    def think(
        self, query: str, options: Optional[ThoughtOptions] = None
    ) -> str:
        past_exchanges = (
            options.history
            if options and options.history is not None
            else glb.past_exchanges
        )
        system_message = (
            options.system_message
            if options and options.system_message is not None
            else self.config.system_message
        )
        messages = format_messages(
            query=query,
            fld_role=c.GROQ_FLD_ROLE,
            fld_content=c.GROQ_FLD_CONTENT,
            role_user=c.GROQ_ROLE_USER,
            role_assistant=c.GROQ_ROLE_ASSISTANT,
            role_system=c.GROQ_ROLE_SYSTEM,
            system_message=system_message,
            past_exchanges=past_exchanges,
        )
        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
            )
            if response.usage:
                update_token_cost(
                    response.usage.prompt_tokens or 0,
                    response.usage.completion_tokens or 0,
                )
            return response.choices[0].message.content or ""
        except Exception as e:
            err_msg = str(e)
            if "model_decommissioned" in err_msg:
                return (
                    f"the model '{self.config.model}' has been decommissioned"
                    ", please use another Groq model."
                )
            return err_msg or c.MSG_LANG_MODEL_ERROR
