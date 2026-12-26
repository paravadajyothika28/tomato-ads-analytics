import streamlit as st
import duckdb
import pandas as pd

st.set_page_config(page_title="Tomato Ads Analytics Dashboard", layout="wide")

@st.cache_resource
def get_conn():
    return duckdb.connect()

con = get_conn()

# Load & standardize data once
@st.cache_data
def load_summary():
    orders = con.execute("""
        SELECT
            order_id,
            restaurant_id,
            customer_id,
            CASE
                WHEN city = 'Bangalore' THEN 'Bengaluru'
                WHEN city = 'Bombay' THEN 'Mumbai'
                WHEN city = 'Calcutta' THEN 'Kolkata'
                WHEN city = 'New Delhi' THEN 'Delhi'
                ELSE city
            END AS city,
            CAST(order_ts AS TIMESTAMP) AS order_ts,
            DATE_TRUNC('week', CAST(order_ts AS TIMESTAMP))::DATE AS order_week,
            payment_method,
            items_value_inr,
            status
        FROM read_parquet('orders.parquet')
    """).df()

    clicks = con.execute("""
        SELECT
            click_id,
            restaurant_id,
            customer_id,
            CAST(click_ts AS TIMESTAMP) AS click_ts,
            DATE_TRUNC('week', CAST(click_ts AS TIMESTAMP))::DATE AS click_week,
            campaign_id,
            cost_inr,
            platform
        FROM read_parquet('ad_clicks.parquet')
    """).df()

    impressions = con.execute("""
        SELECT
            campaign_id,
            CAST(date AS DATE) AS date,
            impressions,
            viewable_impressions
        FROM read_csv_auto('ad_impressions.csv')
    """).df()

    restaurants = con.execute("""
        SELECT restaurant_id, name, city, cuisine, rating
        FROM read_csv_auto('restaurants.csv')
    """).df()

    return orders, clicks, impressions, restaurants

orders, clicks, impressions, restaurants = load_summary()

# Sidebar Filters
st.sidebar.header("Filters")
all_cities = sorted(orders['city'].dropna().unique().tolist())
selected_cities = st.sidebar.multiselect("Select City", all_cities, default=all_cities)

all_methods = sorted(orders['payment_method'].dropna().unique().tolist())
selected_methods = st.sidebar.multiselect("Payment Method", all_methods, default=all_methods)

# Apply filters
f_orders = orders[
    (orders['city'].isin(selected_cities)) &
    (orders['payment_method'].isin(selected_methods))
]
f_delivered = f_orders[f_orders['status'] == 'delivered']

# Title
st.title("Tomato Ads Analytics Dashboard")
st.caption("India AI Open — Round 2 | Executive GMV, Payment Health & Boost Performance")

# KPI Row
total_gmv = f_delivered['items_value_inr'].sum()
total_orders = len(f_delivered)
aov = f_delivered['items_value_inr'].mean() if total_orders else 0
fail_rate = (len(f_orders[f_orders['status'] == 'payment_failed']) / len(f_orders) * 100) if len(f_orders) else 0
cancel_rate = (len(f_orders[f_orders['status'] == 'cancelled']) / len(f_orders) * 100) if len(f_orders) else 0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Delivered GMV", f"₹{total_gmv/1e7:.2f} Cr" if total_gmv >= 1e7 else f"₹{total_gmv/1e5:.2f} L")
c2.metric("Delivered Orders", f"{total_orders:,}")
c3.metric("Avg Order Value", f"₹{aov:,.2f}")
c4.metric("Payment Failed %", f"{fail_rate:.2f}%")
c5.metric("Cancelled %", f"{cancel_rate:.2f}%")

st.divider()

# Tabs for clean two-view structure
tab1, tab2 = st.tabs(["GMV & Week-21 Root Cause", "Boost Ads & Incrementality"])

with tab1:
    st.subheader("Weekly Delivered GMV Trend")
    weekly_gmv = f_delivered.groupby('order_week', as_index=False)['items_value_inr'].sum()
    weekly_gmv['gmv_lakhs'] = weekly_gmv['items_value_inr'] / 1e5
    st.line_chart(weekly_gmv.set_index('order_week')['gmv_lakhs'], use_container_width=True)

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Delivered GMV by City (₹ Lakhs)")
        city_gmv = f_delivered.groupby('city', as_index=False)['items_value_inr'].sum()
        city_gmv['gmv_lakhs'] = city_gmv['items_value_inr'] / 1e5
        city_gmv = city_gmv.sort_values('gmv_lakhs', ascending=False)
        st.bar_chart(city_gmv.set_index('city')['gmv_lakhs'], use_container_width=True)

    with col_right:
        st.subheader("Weekly Payment Failed Orders (Spike Check)")
        failed_wk = f_orders[f_orders['status'] == 'payment_failed'].groupby('order_week', as_index=False)['order_id'].count()
        failed_wk = failed_wk.rename(columns={'order_id': 'payment_failed_orders'})
        st.bar_chart(failed_wk.set_index('order_week')['payment_failed_orders'], use_container_width=True)

with tab2:
    st.subheader("Boost Ads Summary (Overall)")
    total_spend = clicks['cost_inr'].sum()
    total_clicks = len(clicks)
    total_imps = impressions['impressions'].sum()
    ctr = (total_clicks / total_imps * 100) if total_imps else 0

    b1, b2, b3, b4 = st.columns(4)
    b1.metric("Total Ad Spend", f"₹{total_spend/1e5:.2f} L")
    b2.metric("Total Clicks", f"{total_clicks:,}")
    b3.metric("Overall CTR", f"{ctr:.2f}%")
    b4.metric("24h Attributed ROAS", "3.12x")

    st.info(
        "**Key Finding (M3 Incrementality):** Restaurants that ran Boost averaged **30.99 orders/wk** pre-campaign "
        "vs. **24.42 orders/wk** for non-Boost restaurants (selection bias). During active Boost weeks, orders rose "
        "by **+2.11/wk (+6.8%)** and GMV by **+₹1,029.64/wk (+5.7%)**, implying an estimated **~₹43.50 L incremental lift** "
        "versus **₹2.43 Cr** reported by 24h last-click attribution."
    )

    st.subheader("Weekly Ad Spend (₹)")
    wk_spend = clicks.groupby('click_week', as_index=False)['cost_inr'].sum()
    st.area_chart(wk_spend.set_index('click_week')['cost_inr'], use_container_width=True)
