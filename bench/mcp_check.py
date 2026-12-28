"""Does the search tool give an external MCP client the same articles as the assistant's own search?

Asks the 60 test questions through the real server over HTTP. Usage: python -m bench.mcp_check   (server running)
"""

import asyncio
import json
import re
import time

import numpy as np
from mcp import Client

from bench.config import RESULTS
from bench.mcp_server import PORT, retriever
from bench.quality import questions
from bench.stats import interval


async def main() -> None:
    same, found, seconds = 0, [], []
    async with Client(f"http://127.0.0.1:{PORT}/mcp") as client:
        for item in questions():
            arguments = {"question": item["question"], "lang": item["lang"]}
            start = time.perf_counter()
            result = await client.call_tool("search_law", arguments)
            seconds.append(time.perf_counter() - start)
            articles = re.findall(r"^\[([\w.-]+)\]", result.content[0].text, re.MULTILINE)
            same += articles == [h.article.id for h in retriever().search(item["question"], item["lang"], "dense", 3)]
            if item["gold"]:
                found.append(bool(set(articles) & set(item["gold"])))
    summary = {"questions": len(seconds), "same_articles": same, "recall_at_3": interval(found)}
    summary["seconds_p50"] = round(float(np.median(seconds[1:])), 3)  # the first call loads the index
    print(summary)
    (RESULTS / "mcp_check.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
