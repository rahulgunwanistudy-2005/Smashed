from smashed.evaluate import run


async def test_the_promises_hold_without_a_model():
    report = await run(None)
    assert report["conversations"] >= 40
    assert report["false_details_without_a_source"] == 0
    assert report["untrue_sentences_spoken"] == 0
    careful = [r for r in report["results"] if r["kind"] == "careful"]
    assert all(r["expected"] for r in careful), "a careful player was blamed"
    assert report["as_expected"] >= 40
