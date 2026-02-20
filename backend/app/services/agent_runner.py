from __future__ import annotations

import json
import os
from typing import Any

from anthropic import Anthropic
from dotenv import find_dotenv, load_dotenv

from app.models.agent import AgentRunResponse, AgentStep
from app.models.news import ScrapeNewsResponse
from app.services.news_scraper import scrape_and_export_news

DEFAULT_MODEL = "claude-haiku-4-5-20251001"
load_dotenv(find_dotenv())


def run_agentic_news_task(instructions: str, limit_per_source: int) -> AgentRunResponse:
    api_key = os.getenv("CLUDE_SDK_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("CLUDE_SDK_KEY is not set.")

    client = Anthropic(api_key=api_key)
    steps: list[AgentStep] = []
    scrape_result: ScrapeNewsResponse | None = None

    system_prompt = (
        "You are an automation agent. Use the provided tool to scrape BBC and Seznam Zpravy news, "
        "ensure the output contains fields id, news_title, news_category, news_body, news_url, "
        "publisher, date_of_publish, and confirm that a CSV file with YYMMDD date format was created. "
        "User would specify the amount of news to scrape per source or amount of news overall, You should split it uniformly between sources. "
        "Your final response must be valid Markdown."
    )

    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": (
                f"{instructions}\n\n"
                f"Tool argument constraint: use limit_per_source={limit_per_source}."
            ),
        }
    ]

    tools = [
        {
            "name": "scrape_news",
            "description": (
                "Scrape BBC and Seznam Zpravy articles, structure fields, and export to CSV named with YYMMDD."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "limit_per_source": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20,
                        "description": "Maximum articles to scrape per source.",
                    }
                },
                "required": ["limit_per_source"],
            },
        }
    ]

    for _ in range(4):
        response = client.messages.create(
            model=DEFAULT_MODEL,
            max_tokens=1200,
            system=system_prompt,
            messages=messages,
            tools=tools,
        )

        tool_use_blocks = []
        text_chunks: list[str] = []

        for block in response.content:
            if block.type == "text":
                text_chunks.append(block.text)
                steps.append(AgentStep(type="assistant_text", content=block.text.strip()))
            elif block.type == "tool_use":
                tool_use_blocks.append(block)
                steps.append(
                    AgentStep(
                        type="tool_call",
                        content=f"{block.name} with input {json.dumps(block.input)}",
                    )
                )

        if not tool_use_blocks:
            final_text = "\n".join(chunk for chunk in text_chunks if chunk.strip()).strip()
            if not final_text:
                final_text = "Task completed."
            return AgentRunResponse(
                final_response=final_text,
                steps=steps,
                scrape_result=scrape_result,
            )

        assistant_content = []
        for block in response.content:
            if block.type == "text":
                assistant_content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                assistant_content.append(
                    {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    }
                )

        messages.append({"role": "assistant", "content": assistant_content})

        tool_results_content = []
        for tool_block in tool_use_blocks:
            tool_output = _execute_tool(tool_block.name, tool_block.input, limit_per_source)
            if tool_block.name == "scrape_news" and isinstance(tool_output, dict):
                try:
                    scrape_result = ScrapeNewsResponse.model_validate(tool_output)
                except Exception:
                    scrape_result = None

            tool_results_content.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tool_block.id,
                    "content": json.dumps(tool_output, ensure_ascii=False),
                }
            )
            steps.append(
                AgentStep(
                    type="tool_result",
                    content=f"{tool_block.name} returned output",
                )
            )

        messages.append({"role": "user", "content": tool_results_content})

    return AgentRunResponse(
        final_response="Task ended before a final assistant summary was produced.",
        steps=steps,
        scrape_result=scrape_result,
    )


def _execute_tool(name: str, tool_input: dict[str, Any], fallback_limit: int) -> dict[str, Any]:
    if name != "scrape_news":
        return {"error": f"Unknown tool: {name}"}

    limit = tool_input.get("limit_per_source", fallback_limit)
    result = scrape_and_export_news(limit_per_source=int(limit))
    return result.model_dump()
