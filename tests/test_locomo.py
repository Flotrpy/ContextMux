from bench.locomo.run import flatten

SAMPLE = {
    "sample_id": "conv-x",
    "conversation": {
        "speaker_a": "Ana",
        "speaker_b": "Bo",
        "session_1_date_time": "1:56 pm on 8 May, 2023",
        "session_1": [
            {"speaker": "Ana", "dia_id": "D1:1", "text": "I joined a pottery class."},
            {
                "speaker": "Bo",
                "dia_id": "D1:2",
                "text": "Nice!",
                "blip_caption": "a photo of a mug",
            },
        ],
        "session_2_date_time": "10:00 am on 9 June, 2023",
        "session_2": [{"speaker": "Bo", "dia_id": "D2:1", "text": "I adopted a cat."}],
    },
    "qa": [
        {
            "question": "What class did Ana join?",
            "answer": "pottery",
            "evidence": ["D1:1"],
            "category": 4,
        },
        {"question": "Adversarial?", "adversarial_answer": "x", "evidence": [], "category": 5},
    ],
}


def test_flatten_maps_dialog_ids_and_sessions():
    conv, qs = flatten(SAMPLE)
    assert [m["mid"] for m in conv] == ["M-0001", "M-0002", "M-0003"]
    assert conv[1]["text"].endswith("[shares a photo of a mug]")
    assert conv[2]["ts"] - conv[0]["ts"] > 30 * 24 * 3600
    assert len(qs) == 1 and qs[0]["gold_mids"] == ["M-0001"] and qs[0]["type"] == "single-hop"
