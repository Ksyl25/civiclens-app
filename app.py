from fastapi import FastAPI

app = FastAPI(title="CivicLens")


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}
