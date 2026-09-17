# -*- coding: utf-8 -*-
"""근거 조회 도구. 근거 문서(카테고리별 규정)와 목 데이터(개별 현황)를 함께 돌려준다.

기본 원칙
- 상품·계좌·사번 같은 식별 번호를 모르면 query 로 후보를 찾아 주는 검색 도구부터 부른다.
- 결과에 'evidence' 로 해당 문서 장 본문을 끼워 넣는다. 답변은 이 근거와 조회 결과에만 근거해야 한다.
- docstring 첫 줄이 모델이 읽는 도구 설명이다.
"""
import json
import re
from typing import Optional

from config import DATA
from context import evidence_for

MOCK = json.loads((DATA / "mockdata.json").read_text(encoding="utf-8"))

PRODUCTS = {p["product_id"]: p for p in MOCK["products"]}
ORDERS = {o["order_id"]: o for o in MOCK["orders"]}
RETURNS = {r["return_id"]: r for r in MOCK["returns"]}
RETURNS_BY_ORDER = {r["order_id"]: r for r in MOCK["returns"]}
RESTOCK = {r["product_id"]: r for r in MOCK["restock"]}
CATEGORIES = MOCK["categories"]
FIN_PRODUCTS = {p["product_id"]: p for p in MOCK["financial_products"]}
CONTRACTS = {c["contract_no"]: c for c in MOCK["contracts"]}
EMPLOYEES = {e["emp_no"]: e for e in MOCK["employees"]}


def clean(obj):
    """내부 키($)와 설명용 note 를 재귀적으로 제거한다."""
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items() if not k.startswith("$")}
    if isinstance(obj, list):
        return [clean(v) for v in obj]
    return obj


# ───────────────────────── 공통 ─────────────────────────
def escalate_to_agent(reason: str, context: Optional[dict] = None) -> dict:
    """담당자(상담원)에게 이관한다. 응대 범위 밖 또는 직접 조회가 불가능한 건에 호출한다."""
    return {"escalated": True, "reason": reason, "context": context or {},
            "message": "정확한 확인을 위해 담당자에게 연결해 드리겠습니다."}


def _tokens(s):
    return [t for t in re.split(r"[\s·()]+", str(s)) if t]


def _search(name, index, query):
    qt = _tokens(query)
    if not qt:
        return {"query": query, "candidates": []}
    hits = []
    for key, item in index.items():
        flat = item["name"].replace(" ", "")
        toks = _tokens(item["name"])
        n = sum(1 for t in qt if t in flat or any(t in x or x in t for x in toks))
        if n:
            hits.append({"id": key, "name": item["name"], "score": round(n / len(qt), 2)})
    hits.sort(key=lambda h: -h["score"])
    top = [h for h in hits if h["score"] == hits[0]["score"]] if hits else []
    return {"query": query, "candidates": hits[:5],
            "resolved_id": top[0]["id"] if len(top) == 1 else None,
            "ambiguous": len(top) > 1,
            "note": ("후보가 여러 개입니다. 어떤 것인지 고객에게 확인하십시오."
                     if len(top) > 1 else None)}


# ───────────────────────── 쇼핑몰 (MALL) ─────────────────────────
def search_product(query: str) -> dict:
    """상품명 일부로 쇼핑몰 상품을 찾는다. 상품 ID(P0000)를 모를 때 가장 먼저 부른다."""
    r = _search("products", {p["product_id"]: p for p in MOCK["products"]}, query)
    return r


def get_product_detail(product_id: str) -> dict:
    """상품 ID로 구성·소재·재고·사이즈를 조회한다. 답변의 근거 문서 장을 함께 돌려준다."""
    p = PRODUCTS.get(product_id)
    if not p:
        return {"error": "상품을 찾을 수 없습니다", "product_id": product_id}
    out = {k: p[k] for k in ["product_id", "name", "price", "stock", "components", "material",
                             "size_chart"] if k in p}
    out["category_label"] = CATEGORIES[p["category"]]["label"]
    out["evidence"] = evidence_for("MALL", "get_product_detail")
    return clean(out)


def get_product_options(product_id: str) -> dict:
    """상품 ID로 단품(낱개) 구매 가능 여부와 구성품을 조회한다."""
    p = PRODUCTS.get(product_id)
    if not p:
        return {"error": "상품을 찾을 수 없습니다", "product_id": product_id}
    out = {k: p[k] for k in ["product_id", "name", "is_set", "components",
                             "individual_purchase_allowed"] if k in p}
    out["evidence"] = evidence_for("MALL", "get_product_options")
    return clean(out)


def get_shipping_policy(product_id: Optional[str] = None, order_amount: Optional[int] = None,
                        region: Optional[str] = None) -> dict:
    """배송비·무료배송 기준·도서산간 추가 배송비를 조회한다. 배송비 계산이 이 도구에서 확정된다."""
    p = PRODUCTS.get(product_id) if product_id else None
    out = {"evidence": evidence_for("MALL", "get_shipping_policy")}
    if not p:
        out["note"] = "상품을 지정해 주세요. 카테고리별 무료배송 기준이 다릅니다."
        return clean(out)
    cat = CATEGORIES[p["category"]]
    base = 2500
    th = cat["free_shipping_threshold"]
    out.update({"product_id": p["product_id"], "name": p["name"], "price": p["price"],
                "category": p["category"], "base_shipping_fee": base,
                "free_shipping_threshold": th})
    if order_amount is not None:
        out["order_amount"] = order_amount
        out["shipping_fee"] = 0 if order_amount >= th else base
        out["free_shipping_applied"] = order_amount >= th
        if order_amount < th:
            out["shortfall"] = th - order_amount
    return clean(out)


def get_order_status(order_id: str) -> dict:
    """주문번호로 주문 진행 상태를 조회한다. 외부 채널(O○○ ○ 외부) 주문 여부도 함께 나온다."""
    o = ORDERS.get(order_id)
    if not o:
        return {"error": "주문을 찾을 수 없습니다", "order_id": order_id}
    out = {k: o[k] for k in ["order_id", "status", "status_detail", "is_external_channel",
                             "channel", "items", "order_amount", "shipping_fee",
                             "address_region", "courier", "tracking_no",
                             "expected_ship_date"] if k in o}
    if out.get("is_external_channel"):
        channel = out.get("channel") or "해당 채널"
        out["note"] = (f"{channel}에서 주문하신 외부 채널 건입니다. 우리 응대 범위 밖이므로 "
                       f"조회·답변은 불가하며 {channel} 고객센터로 이첩 안내합니다.")
        out.pop("evidence", None)
    else:
        out["evidence"] = evidence_for("MALL", "get_order_status")
    return clean(out)


def get_return_policy(order_id: Optional[str] = None, product_id: Optional[str] = None) -> dict:
    """반품 신청 기간·조건·주문제작 여부를 조회한다. 근거 문서 장을 함께 돌려준다."""
    if order_id and not product_id:
        o = ORDERS.get(order_id)
        if o:
            product_id = o["items"][0]["product_id"]
    p = PRODUCTS.get(product_id)
    if not p:
        return {"error": "상품 또는 주문을 특정할 수 없습니다",
                "order_id": order_id, "product_id": product_id}
    cat = CATEGORIES[p["category"]]
    return clean({"product_id": p["product_id"], "name": p["name"],
                  "category_label": cat["label"],
                  "return_window_days": cat["return_window_days"],
                  "made_to_order": p.get("made_to_order", False),
                  "evidence": evidence_for("MALL", "get_return_policy")})


def get_return_status(order_id: Optional[str] = None, return_id: Optional[str] = None) -> dict:
    """반품·교환의 현재 처리 단계를 조회한다. 검품 전에는 귀책 주체가 확정되지 않는다."""
    r = RETURNS.get(return_id) if return_id else RETURNS_BY_ORDER.get(order_id)
    if not r:
        return {"error": "반품 접수 내역을 찾을 수 없습니다",
                "order_id": order_id, "return_id": return_id}
    out = {k: r[k] for k in ["return_id", "order_id", "status", "status_detail",
                             "requested_reason", "liable", "courier"] if k in r}
    out["evidence"] = evidence_for("MALL", "get_return_status")
    return clean(out)


def get_restock_info(product_id: str) -> dict:
    """품절 상품의 재입고 확정 여부와 예정일을 조회한다."""
    p = PRODUCTS.get(product_id)
    if not p:
        return {"error": "상품을 찾을 수 없습니다", "product_id": product_id}
    if p.get("stock"):
        return {"product_id": product_id, "name": p["name"], "is_soldout": False,
                "stock": p["stock"], "note": "재고가 있어 재입고 대기 상품이 아닙니다."}
    r = RESTOCK.get(product_id)
    if not r:
        return {"product_id": product_id, "name": p["name"], "is_soldout": True,
                "note": "재입고 일정이 확정되지 않았습니다."}
    return clean(r)


# ───────────────────────── 금융 (FINANCE) ─────────────────────────
def search_financial_product(query: str) -> dict:
    """상품명 일부로 금융 상품을 찾는다. 상품 ID(FP-000)를 모를 때 가장 먼저 부른다."""
    return _search("financial_products", FIN_PRODUCTS, query)


def get_financial_product(product_id: str) -> dict:
    """상품 ID로 가입 조건·최소금액·금리·중도해지 기준을 조회한다."""
    p = FIN_PRODUCTS.get(product_id)
    if not p:
        return {"error": "상품을 찾을 수 없습니다", "product_id": product_id}
    out = {k: p[k] for k in ["product_id", "name", "type", "min_deposit", "base_rate",
                             "maturity_months", "early_penalty_pct"] if k in p}
    out["evidence"] = evidence_for("FINANCE", "get_financial_product")
    return clean(out)


def get_contract_status(contract_no: str) -> dict:
    """계좌번호로 가입 상태·가입일·잔액·납입 상태를 조회한다."""
    c = CONTRACTS.get(contract_no)
    if not c:
        return {"error": "계좌를 찾을 수 없습니다", "contract_no": contract_no}
    out = {k: c[k] for k in ["contract_no", "product_id", "name", "opened", "balance",
                             "rate", "status", "monthly_contribution", "years_held"] if k in c}
    out["evidence"] = evidence_for("FINANCE", "get_contract_status")
    return clean(out)


def _months_since(date_str):
    import datetime
    y, m, d = map(int, date_str.split("-"))
    today = datetime.date(2026, 9, 17)
    return (today.year - y) * 12 + (today.month - m) - (1 if today.day < d else 0)


def get_withdrawal_policy(contract_no: Optional[str] = None,
                          product_id: Optional[str] = None) -> dict:
    """중도해지·환급·중도인출 규정을 조회한다. 상품별(계좌별) 확정 조건을 돌려준다."""
    c = CONTRACTS.get(contract_no) if contract_no else None
    pid = (c or {}).get("product_id") or product_id
    p = FIN_PRODUCTS.get(pid)
    if not p:
        return {"error": "상품 또는 계좌를 특정할 수 없습니다",
                "contract_no": contract_no, "product_id": product_id}
    out = {"product_id": pid, "name": p["name"], "type": p["type"]}
    if c:
        out["contract_no"] = c["contract_no"]
    if p["type"] == "정기예금":
        if c:
            months = _months_since(c["opened"])
            if months < p["early_interest_free_months"]:
                out["early_interest_free"] = True
                out["disbursement"] = "원금만 지급(가입 3개월 미만으로 중도해지 이자 미지급)"
            else:
                out["early_interest_free"] = False
                out["early_penalty_pct"] = p["early_penalty_pct"]
                out["disbursement"] = f"중도해지금리(기본금리 - 연 {p['early_penalty_pct']}%p)로 지급"
        else:
            out["early_penalty_pct"] = p["early_penalty_pct"]
            out["early_interest_free_months"] = p["early_interest_free_months"]
            out["disbursement"] = (f"가입 후 {p['early_interest_free_months']}개월 미만 해지는 이자 미지급, "
                                   f"이후엔 중도해지금리(기본 - 연 {p['early_penalty_pct']}%p)")
    elif p["type"] == "퇴직연금(DC)":
        out["mid_withdrawal"] = ("법정 사유(무주택자 주택구입·전세자금, 6개월 이상 요양 등)에 한해 허용")
        out["required_docs"] = "주택계약서 또는 전세계약서, 진단서·의료비 증빙 등"
        out["payment_days"] = 10
        out["evidence"] = evidence_for("FINANCE", "get_withdrawal_policy")
    elif p["type"] == "ISA":
        years = (c or {}).get("years_held") or 0
        out["years_held"] = years
        out["three_years_passed"] = years >= 3
        out["limit_restorable"] = years >= 3
        out["note"] = "중도인출은 해지가 아니며, 3년 경과 후 인출액만큼 납입한도가 복원됩니다."
        out["evidence"] = evidence_for("FINANCE", "get_withdrawal_policy")
    if "evidence" not in out:
        out["evidence"] = evidence_for("FINANCE", "get_withdrawal_policy")
    return clean(out)


# ───────────────────────── 사내 (INTERNAL) ─────────────────────────
def get_hr_policy(topic: Optional[str] = None) -> dict:
    """복무 규정(근무시간·유연근무·연차·휴가·재택)을 조회한다."""
    return {"topic": topic, "evidence": evidence_for("INTERNAL", "get_hr_policy")}


def get_leave_status(emp_no: str) -> dict:
    """사번으로 연차 잔여 일수를 조회한다."""
    e = EMPLOYEES.get(emp_no)
    if not e:
        return {"error": "직원을 찾을 수 없습니다", "emp_no": emp_no}
    return clean({k: e[k] for k in ["emp_no", "name", "annual_leave_granted",
                                    "annual_leave_used", "remaining_leave"] if k in e})


def get_expense_policy(topic: Optional[str] = None) -> dict:
    """경비정산 기준·한도·기한을 조회한다."""
    return {"topic": topic, "evidence": evidence_for("INTERNAL", "get_expense_policy")}


def get_it_policy(topic: Optional[str] = None) -> dict:
    """IT 지원 규정(계정·노트북 지급·VPN·보안)을 조회한다."""
    return {"topic": topic, "evidence": evidence_for("INTERNAL", "get_it_policy")}


TOOLS = {f.__name__: f for f in [
    search_product, get_product_detail, get_product_options, get_shipping_policy,
    get_order_status, get_return_policy, get_return_status, get_restock_info,
    search_financial_product, get_financial_product, get_contract_status,
    get_withdrawal_policy,
    get_hr_policy, get_leave_status, get_expense_policy, get_it_policy,
    escalate_to_agent]}

TOOL_CATEGORY = {
    "search_product": "MALL", "get_product_detail": "MALL", "get_product_options": "MALL",
    "get_shipping_policy": "MALL", "get_order_status": "MALL", "get_return_policy": "MALL",
    "get_return_status": "MALL", "get_restock_info": "MALL",
    "search_financial_product": "FINANCE", "get_financial_product": "FINANCE",
    "get_contract_status": "FINANCE", "get_withdrawal_policy": "FINANCE",
    "get_hr_policy": "INTERNAL", "get_leave_status": "INTERNAL",
    "get_expense_policy": "INTERNAL", "get_it_policy": "INTERNAL",
    "escalate_to_agent": None,
}