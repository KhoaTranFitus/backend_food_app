"""Exercise the signed local API against the project catalog. No external providers."""

import check_local as qa


def main():
    call = qa.call
    call("features", status=401)
    _, _, a = qa.create("EF")
    _, _, b = qa.create("Other")
    assert call("features", token=a) == dict(search=False, routing=False, ai=False)
    call("chat", dict(message="food"), status=401)
    call("map/address", dict(query="test"), status=401)
    call("get-route", {}, status=401)
    call("chatbot/create-route", {}, status=401)
    choices = call("map/address", dict(query="Haidilao"), a)["results"]
    assert 3 <= len(choices) <= 10
    ids = [p["id"] for p in choices if "Hồ Chí Minh" in p["address"]][:3]
    assert len(ids) == 3
    assert not call(
        "get-route",
        dict(start_lat=10.7, start_lon=106.5, end_lat=10.8, end_lon=106.6),
        a,
    )["coordinates"]
    for rid in ids:
        call("favorite/toggle-restaurant", dict(restaurant_id=rid, favorite=True), a)
    assert len(call("chatbot/favorites-for-route", token=a)["favorites"]) == 3
    data = dict(restaurant_ids=ids)
    call("chatbot/create-route", data, b, 403)
    for start in (None, dict(lat=10.7, lon=106.6)):
        p = call("chatbot/create-route", dict(data, user_location=start), a)
        assert p["route_status"] == "unavailable" and p["route_coordinates"] == []
        assert (
            p["total_segments"] == p["missing_segments"] == (2 if start is None else 3)
        )
        assert set(ids) == {row["id"] for row in p["route"]}
        order = [row["id"] for row in p["route"]]
        again = call(
            "chatbot/create-route",
            dict(restaurant_ids=order, user_location=start, preserve_order=True),
            a,
        )
        assert [row["id"] for row in again["route"]] == order
    print(
        "PASS authenticated endpoints, catalog, 3 branches, owner, 2/3 legs, retry order"
    )

    def chat(q, token=a, prev=None):
        body = {"message": q}
        if prev:
            body.update({k: prev[k] for k in ("conversation_id", "context")})
        result = call("chat", body, token)
        assert result["source"] == "catalog" and len(result["recommendations"]) <= 3
        for row in result["recommendations"]:
            ref = call("restaurants/" + row["item"]["id"], token=token)["restaurant"]
            assert row["item"]["name"] == ref["name"]
        return result

    def names(result):
        return [row["item"]["name"] for row in result["recommendations"]]

    pho = names(chat("Gợi ý quán phở"))
    assert pho and pho == names(chat("goi y quan pho"))
    assert all("pizza" not in name.lower() for name in pho)
    pasta_options = chat("Có quán nào bán mì Ý không?")["recommendations"]
    assert pasta_options and all("Mì Ý" in row["detail"] for row in pasta_options)
    assert "Phô Mai" not in chat("Phở ở TP.HCM")["bot_response"]
    assert (
        "Nước Lẩu Cà Chua"
        in chat("Haidilao Vạn Hạnh Mall có những món gì?")["bot_response"]
    )
    assert "cơ sở" in chat("Quán cơm gần Hcmus")["intro"]
    pasta = chat("Mì Ý Sốt Bò Bằm dưới 50k")
    assert "40.000đ" in pasta["bot_response"] and "Jollibee" in names(pasta)
    assert not names(chat("Dưới 40k thì sao?", prev=pasta))
    assert not names(chat("Rẻ hơn thì sao?", prev=pasta))
    assert names(chat("Tối đa 40 nghìn", prev=pasta)) == names(pasta)
    soup = chat("Nước Lẩu Cà Chua ở Haidilao Van Hanh Mall")
    assert (
        names(soup) == ["Haidilao Van Hanh Mall"] and "80.000đ" in soup["bot_response"]
    )
    assert not names(chat("Nước Lẩu Cà Chua ở Haidilao Crescent Mall"))
    assert "Chưa có thực đơn" in chat("Haidilao Crescent Mall")["bot_response"]
    saved = chat("Gợi ý những quán trong danh sách yêu thích của tôi")
    assert {r["item"]["id"] for r in saved["recommendations"]} == set(ids)
    assert not names(chat("Chỉ quán đã lưu", b, prev=saved))
    call("chat", dict(message="a" * 501), a, 400)
    print(
        "PASS search, dish prices, branch identity, clarification, follow-ups, ownership"
    )
    for rid in ids:
        call("favorite/toggle-restaurant", dict(restaurant_id=rid, favorite=False), a)
    for token in (a, b):
        call("logout", {}, token)
    print("PASS", qa.count, "local HTTP requests")


if __name__ == "__main__":
    main()
