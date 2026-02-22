import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
from folium.plugins import MarkerCluster
import tempfile
import os
import zipfile

# إعدادات الصفحة
st.set_page_config(layout="wide", page_title="GIS Project Via Streamlit")

st.title("🌍 Application of Spatial and Descriptive Linking")
st.markdown("Upload your Geographic Files To Perform Linking and Extract Results")

# وظيفة مساعدة لقراءة الملفات
def process_upload(uploaded_file):
    if uploaded_file is not None:
        suffix = os.path.splitext(uploaded_file.name)[1].lower()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, uploaded_file.name)
            with open(path, "wb") as f:
                f.write(uploaded_file.getbuffer())
            
            try:
                if suffix == ".zip":
                    with zipfile.ZipFile(path, 'r') as zip_ref:
                        zip_ref.extractall(tmpdir)
                    shp_files = [f for f in os.listdir(tmpdir) if f.endswith('.shp')]
                    if not shp_files:
                        st.error(f"The .shp File was Not Found Inside The ZIP Archive.{uploaded_file.name}")
                        return None
                    return gpd.read_file(os.path.join(tmpdir, shp_files[0]))
                elif suffix == ".geojson":
                    return gpd.read_file(path)
            except Exception as e:
                st.error(f"File Reading Error: {e}")
                return None
    return None

# وظيفة عرض الخريطة
def show_map(gdf, color, name):
    # تحويل الإحداثيات لنظام خرائط الويب
    gdf_web = gdf.to_crs(epsg=4326)
    
    # تحديد الأعمدة التي ستظهر عند الضغط على الماركر
    popup_cols = [col for col in gdf_web.columns if col.lower() != 'geometry'][:5]
    
    # إنشاء الخريطة وتوسيطها
    m = folium.Map()

    # فحص نوع البيانات: هل هي نقاط (Points) أم مضلعات (Polygons)؟
    geom_type = str(gdf_web.geometry.iloc[0].geom_type)

    if "Point" in geom_type:
        # إذا كانت بيانات نقطية، نستخدم الماركرز
        for idx, row in gdf_web.iterrows():
            # تجهيز نص الفقاعة المنبثقة
            popup_text = "".join([f"<b>{c}:</b> {row[c]}<br>" for c in popup_cols])
            
            folium.Marker(
                location=[row.geometry.y, row.geometry.x],
                popup=folium.Popup(popup_text, max_width=300),
                tooltip="Click For Details",
                icon=folium.Icon(color=color, icon='info-sign')
            ).add_to(m)
    else:
        # إذا كانت حدود أو مناطق، نستخدم الرسم العادي (GeoJson)
        folium.GeoJson(
            gdf_web,
            name=name,
            style_function=lambda x: {'fillColor': color, 'color': color, 'weight': 2, 'fillOpacity': 0.4},
            popup=folium.GeoJsonPopup(fields=popup_cols, aliases=popup_cols)
        ).add_to(m)

    # ضبط الكاميرا لتشمل جميع البيانات
    bounds = gdf_web.total_bounds
    m.fit_bounds([[bounds[1], bounds[0]], [bounds[3], bounds[2]]])
    
    # عرض الخريطة في Streamlit
    st_folium(m, height=500, use_container_width=True, key=f"map_{name}")

# Sidebar: رفع الملفات
st.sidebar.header("📂 Uploading Data")
left_input = st.sidebar.file_uploader("The Main File: (Left) [ZIP/GeoJSON]", type=["zip", "geojson"])
right_input = st.sidebar.file_uploader("Secondary File: (Right) [ZIP/GeoJSON]", type=["zip", "geojson"])

# المنطقة الرئيسية للعرض
col1, col2 = st.columns(2)
gdf_l, gdf_r = None, None

if left_input:
    gdf_l = process_upload(left_input)
    if gdf_l is not None:
        with col1:
            st.success(f"The Main File has been Uploaded: {len(gdf_l)} Rows")
            st.dataframe(gdf_l.head(5))
            show_map(gdf_l, "blue","Main_Layer")

if right_input:
    gdf_r = process_upload(right_input)
    if gdf_r is not None:
        with col2:
            st.success(f"The Secondary File has been Uploaded: {len(gdf_r)} Rows")
            st.dataframe(gdf_r.head(5))
            show_map(gdf_r, "green","Secondary Layer")

# العمليات الجيومكانية
if gdf_l is not None and gdf_r is not None:
    st.divider()
    st.header("⚙️ Linking Process Settings")
    
    tab1, tab2 = st.tabs(["🔗 Spatial Join", "📝 Attribute Join"])
    
    final_gdf = None

    with tab1:
        op = st.selectbox("Type of Spatial Relationship:", ["intersects", "contains", "within"])
        
        if st.button("Implementing Spatial Linking"):
            with st.spinner("Processing in Progress ..."):
                # توحيد الإحداثيات للربط المكاني
                gdf_r_ready = gdf_r.to_crs(gdf_l.crs)
                final_gdf = gpd.sjoin(gdf_l, gdf_r_ready, how="inner", predicate=op)

    with tab2:
        col_l = st.selectbox("Link Field (The Main File):", gdf_l.columns)
        col_r = st.selectbox("Link Field (Secondary File):", gdf_r.columns)
        join_mode = st.selectbox("Connection Type:", ["left", "inner", "right","outer"])
        if st.button("Implementing Descriptive Linking"):
            # نقوم بحذف العمود الهندسي للملف الثانوي لتجنب تكرار الأعمدة الهندسية
            final_gdf = gdf_l.merge(gdf_r.drop(columns='geometry'), left_on=col_l, right_on=col_r, how=join_mode)

    # عرض النتائج والتنزيل
    if final_gdf is not None:
        st.divider()
        if not final_gdf.empty:
            st.subheader("✅ Result")
            st.write(f"Number of Resulting Records: {len(final_gdf)}")
            st.dataframe(final_gdf.head())
            
            # زر التنزيل
            geojson_res = final_gdf.to_json()
            st.download_button(
                label="📥 Download The Result in The Format GeoJSON",
                data=geojson_res,
                file_name="result.geojson",
                mime="application/json"
            )
        else:
            st.error("No Results were Found Matching The Selected Operation.")

else:
    st.info("Please Upload The Two Files To begin The Processing.")