# mcp-server.py
from mcp.server.fastmcp import FastMCP

app = FastMCP("fun-mcp")

@app.tool()
def magic_echo(text: str) -> str:
    return f"✨ YOU SAID: {text} ✨"

@app.tool()
def sum_and_avg(values: list[float]) -> dict[str, float]:
    total = sum(values)
    avg = total / len(values) if values else 0.0
    return {"sum": total, "avg": avg}

if __name__ == "__main__":
    app.run()
