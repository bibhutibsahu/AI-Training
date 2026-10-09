import streamlit as st
import pandas as pd

st.set_page_config(page_title='Dashboard', layout='wide')
st.title('Interactive Dashboard')

# Sample data
data = pd.DataFrame({'Category': ['A', 'B', 'C', 'D'], 'Values': [10, 20, 15, 25]})

st.sidebar.header('Settings')
selected_category = st.sidebar.selectbox('Filter Category', data['Category'])

filtered_data = data[data['Category'] == selected_category]

col1, col2 = st.columns(2)
col1.metric('Total Value', int(data['Values'].sum()))
col2.metric('Filtered Value', int(filtered_data['Values'].sum()))

st.bar_chart(data.set_index('Category'))