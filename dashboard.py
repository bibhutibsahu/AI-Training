import streamlit as st
import pandas as pd
from house_data import build_house_database

st.title('Bangalore Real Estate Dashboard')

@st.cache_data
def load_data():
    # Opens house_prices.db, and fills it from the Excel file the first time (if the table is missing)
    conn = build_house_database()
    df = pd.read_sql('SELECT * FROM bangalore_houses WHERE valid_listing = 1', conn)
    conn.close()
    return df

df = load_data()

location = st.selectbox('Select Location', df['location'].unique())
filtered_df = df[df['location'] == location]

st.metric('Average Price (Lakhs)', f"{filtered_df['price_lakhs'].mean():.2f} Lakhs")
st.dataframe(filtered_df[['bhk', 'price_lakhs', 'total_sqft', 'price_per_sqft']])
