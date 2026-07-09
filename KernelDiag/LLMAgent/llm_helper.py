from openai import OpenAI, DefaultHttpxClient
import httpx
from datetime import datetime
import re

class LLMHelper:
    def __init__(self, llm_setting, http_proxy):
        self.client = OpenAI(
            base_url=llm_setting.BASE_URL,
            api_key=llm_setting.API_KEY,
            http_client=DefaultHttpxClient(
                proxy=http_proxy,
                transport=httpx.HTTPTransport(local_address="0.0.0.0"),
            ),
        )
        self.model = llm_setting.MODEL

    def query(self, prompt, number_of_result=1, temperature=0):

        completion = self.client.chat.completions.create(
            model=self.model,
            messages=prompt,
            temperature=temperature,
            n=number_of_result,
            extra_body={"enable_thinking": True},
            stream=True,
            stream_options={"include_usage": True}
        )

        return completion

    def query_without_reason(self, prompt, number_of_result=1, temperature=0):

        completion = self.client.chat.completions.create(
            model=self.model,
            messages=prompt,
            temperature=temperature,
            n=number_of_result,
        )
        return completion

