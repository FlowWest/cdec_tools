from fetch_cdec import fetch_cdec, fetch_cdec_multi

data = fetch_cdec(
    station="RVB",
    sensor_num=100,
    dur_code="E",
    start_date="2026-07-20",
    # end_date="2025-01-03",
)
data.to_csv("sample_data.csv", index=False)

# multi_station_data = fetch_cdec_multi(
#     stations=["RVB", "MAL"],
#     sensor_num=100,
#     dur_code="E",
#     start_date="2025-01-01",
#     end_date="2025-01-03",
# )
# multi_station_data.to_csv("multi_station_sample_data.csv", index=False)
# print(multi_station_data.head())
