from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import CurrentUser, require_admin
from app.models.order import Order, OrderItem
from app.schemas.analytics import (
    OrderAnalyticsData,
    RevenueBucket,
    TopSellingProduct,
)
from app.schemas.response import ApiResponse

router = APIRouter(prefix="/api/v1/orders/admin/analytics", tags=["order analytics"])
REVENUE_STATUSES = ("CONFIRMED", "COMPLETED")


def _created_at_filters(start_date: date | None, end_date: date | None) -> list:
    filters = []
    if start_date is not None:
        filters.append(Order.created_at >= datetime.combine(start_date, time.min))
    if end_date is not None:
        filters.append(Order.created_at < datetime.combine(end_date + timedelta(days=1), time.min))
    return filters


@router.get("", response_model=ApiResponse[OrderAnalyticsData])
def get_order_analytics(
    period: Literal["day", "month"] = Query(default="month"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    top_limit: int = Query(default=10, ge=1, le=50),
    current_user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date phải nhỏ hơn hoặc bằng end_date",
        )

    date_filters = _created_at_filters(start_date, end_date)
    total_orders = db.scalar(
        select(func.count(Order.id)).where(*date_filters)
    ) or 0

    revenue_filters = [*date_filters, Order.status.in_(REVENUE_STATUSES)]
    total_revenue = db.scalar(
        select(func.coalesce(func.sum(Order.final_amount), 0)).where(*revenue_filters)
    ) or 0

    if period == "day":
        period_expression = func.date(Order.created_at)
        revenue_rows = db.execute(
            select(period_expression.label("period"), func.sum(Order.final_amount).label("revenue"))
            .where(*revenue_filters)
            .group_by(period_expression)
            .order_by(period_expression.asc())
        ).all()
        revenue_by_period = [
            RevenueBucket(
                period=row.period.isoformat() if hasattr(row.period, "isoformat") else str(row.period),
                revenue=row.revenue,
            )
            for row in revenue_rows
        ]
    else:
        year_expression = extract("year", Order.created_at)
        month_expression = extract("month", Order.created_at)
        revenue_rows = db.execute(
            select(
                year_expression.label("year"),
                month_expression.label("month"),
                func.sum(Order.final_amount).label("revenue"),
            )
            .where(*revenue_filters)
            .group_by(year_expression, month_expression)
            .order_by(year_expression.asc(), month_expression.asc())
        ).all()
        revenue_by_period = [
            RevenueBucket(
                period=f"{int(row.year):04d}-{int(row.month):02d}",
                revenue=row.revenue,
            )
            for row in revenue_rows
        ]

    top_product_rows = db.execute(
        select(
            OrderItem.product_id,
            OrderItem.product_name,
            func.sum(OrderItem.quantity).label("sold_quantity"),
            func.sum(OrderItem.subtotal).label("revenue"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(*date_filters, Order.status.in_(REVENUE_STATUSES))
        .group_by(OrderItem.product_id, OrderItem.product_name)
        .order_by(
            func.sum(OrderItem.quantity).desc(),
            func.sum(OrderItem.subtotal).desc(),
            OrderItem.product_id.asc(),
        )
        .limit(top_limit)
    ).all()
    top_products = [
        TopSellingProduct(
            product_id=row.product_id,
            product_name=row.product_name,
            sold_quantity=row.sold_quantity,
            revenue=row.revenue,
        )
        for row in top_product_rows
    ]

    return ApiResponse(
        success=True,
        code="ORDER_ANALYTICS_RETRIEVED",
        message="Lấy thống kê doanh thu và sản phẩm bán chạy thành công",
        data=OrderAnalyticsData(
            period=period,
            start_date=start_date,
            end_date=end_date,
            total_orders=total_orders,
            total_revenue=total_revenue,
            revenue_by_period=revenue_by_period,
            top_products=top_products,
        ),
    )
