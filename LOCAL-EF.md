# FoodApp local 3.6E–F · Vận hành

## Mặc định 0đ

Compose chính chỉ chạy Flask, Firebase Emulator và Mailpit. Không cần khóa TomTom, Cloudflare hoặc OpenAI. Dùng `scripts/local.ps1 start` để build lần đầu. Nếu đang chạy A–D và muốn giữ nguyên hai dịch vụ còn lại, từ thư mục backend chạy

```powershell
docker compose --env-file .env.example -f compose.local.yaml -p foodapp-36 build --provenance=false api
docker compose --env-file .env.example -f compose.local.yaml -p foodapp-36 up -d --no-deps --no-build --pull never --wait api
python scripts/check_local.py
python scripts/check_discovery.py
```

Kiểm thử chỉ dùng tài khoản .test và hộp thư Mailpit trên máy. Dừng đúng cách qua `scripts/local.ps1 stop` để emulator xuất trạng thái vào volume. Khi muốn quay lại A–D, chạy lại image đã giữ trước E–F với cấu hình Compose chính và bản mã frontend tương ứng. Không xóa volume.

## API cần phiên local

| API | Hành vi |
|---|---|
| GET /api/features | Trạng thái search, routing, ai. Giá trị true thể hiện cấu hình cục bộ và bộ đếm còn lượt. Đây không phải truy vấn số dư nhà cung cấp |
| POST /api/map/address | query dài 1–150 ký tự. Trả tối đa 10 kết quả local, sau đó mới cho phép người dùng gửi lại với external=true khi không có kết quả |
| POST /api/get-route | start_lat, start_lon, end_lat, end_lon. Chỉ trả hình học khi dịch vụ thành công. Tọa độ sai hoặc điểm quá gần bị từ chối |
| GET /api/chatbot/favorites-for-route | Lấy quán yêu thích theo UID phiên |
| POST /api/chatbot/create-route | 2–5 restaurant_ids không trùng và thuộc tài khoản, user_location tùy chọn. preserve_order=true khi thử lại. Gửi X-FoodApp-Contract phiên bản 2. Thiếu chặng thì trả route, số chặng, trạng thái và route_coordinates rỗng. Các trường cũ giữ khoảng cách địa lý ước tính. Trường road_distance_m của tuyến và từng điểm là số mét đi đường khi có đủ dữ liệu TomTom |
| POST /api/chat | message 1–500 ký tự, conversation_id và context của câu trả lời trước. Trả intro, bot_response, recommendations, source, context và prompt_version. Nội dung hiển thị luôn được dựng từ danh mục phía server |

## Ma trận đường đi và TSP mở

Bản đồ TP.HCM lấy từ [BBBike Saigon](https://download.bbbike.org/osm/bbbike/Saigon/). Dữ liệu © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. [OSRM](https://github.com/Project-OSRM/osrm-backend) chạy trong mạng Docker riêng, dùng cấu hình ô tô ưu tiên độ dài. Không công bố cổng dịch vụ đường đi. Không lưu GPS trong mã, log hay báo cáo.

Lần đầu chọn một thư mục mới ngoài repo rồi chạy lệnh chuẩn bị bản đồ. Bỏ qua bước này khi đã có tập tin Saigon.osrm.mldgr và các tệp đi kèm.

```powershell
$env:FOODAPP_ROADS = 'D:\24C02\FoodApp-local\roads-saigon-v1'
./scripts/prepare-roads.ps1 -Directory $env:FOODAPP_ROADS
```

Trong PowerShell mới, đặt lại biến FOODAPP_ROADS hoặc truyền -RoadsDirectory cho scripts/local.ps1. Trong thư mục backend, các lệnh sau khởi động và kiểm tra bản cục bộ không dùng khóa.

```powershell
./scripts/local.ps1 start -RoadsDirectory 'D:\24C02\FoodApp-local\roads-saigon-v1'
./scripts/local.ps1 check -RoadsDirectory 'D:\24C02\FoodApp-local\roads-saigon-v1'
```

Khi tự chạy Compose, thêm -f compose.roads.yaml sau các tệp Compose đang dùng. Bộ kiểm thử scripts/check_local_roads.py dùng đúng 3 quán công khai ở TP.HCM, đối chiếu 6 thứ tự ghé, tuyến 5 quán và đường đi ngoài vùng bằng tài khoản .test. Dịch vụ xác thực và Mailpit vẫn chỉ dùng trên máy. Không cần TomTom cho các tuyến trong vùng. Không bật cấu hình thử để chạy bài kiểm tra.

Đầu vào là GPS và 2–5 quán đã lưu. Nếu người dùng đồng ý đi từ quán đầu thì quán đó cố định. OSRM Table trả ma trận có hướng. Bộ giải duyệt tối đa 5! = 120 thứ tự, chọn tổng độ dài nhỏ nhất và kết thúc tại quán cuối, giữ thứ tự chọn khi bằng nhau. Cạnh không tới được có chi phí vô hạn. OSRM Route trả đường vẽ theo đúng thứ tự. Loại hình học bị đứt, nhầm cấu hình hoặc lệch quá 2 m mỗi chặng so với ma trận. Không tự nối điểm bằng đường thẳng. Dữ liệu đường có thể khác thực tế và không có tắc đường trực tiếp.

Khi GPS hoặc quán ở ngoài vùng, cách đường quá 120 m, hoặc máy định tuyến không hoạt động, backend chỉ tối ưu khoảng cách địa lý và không vẽ đường giả. Nếu đã cấu hình cả Matrix và Routing, có thể chấp thuận riêng trên điện thoại để thử [TomTom Matrix v2](https://docs.tomtom.com/matrix-routing-v2-api/documentation/synchronous-matrix). Không tự gửi ra ngoài. Backend so sánh độ dài của các tuyến nhanh mà dịch vụ trả về. Một lần thử 3 quán có GPS dùng 4 × 3 = 12 ô và tối đa một yêu cầu Calculate Route. Nếu không bật compose.roads.yaml, bản cơ bản dùng thứ tự theo ma trận địa lý và chỉ dùng TomTom để vẽ khi đã đồng ý.

Phản hồi có ordering thuộc road_tsp, tomtom_tsp, geographic_tsp hoặc preserved. Trường route_source cho biết nguồn đường vẽ. Các trường v2 cũ vẫn là ước tính đường chim bay. Trường road_distance_m ghi số mét thực tế theo dữ liệu đường bộ khi có đủ các chặng. Log chỉ ghi nguồn, trạng thái, số điểm và việc có điểm xuất phát. Thử lại giữ thứ tự cũ. Tạo tuyến mới để tối ưu lại theo GPS mới.

## Thử ngoài có điều kiện

Không bật chỉ vì đã có khóa. Chỉ thực hiện khi người dùng cho phép và tài khoản đã được kiểm tra đúng sản phẩm, còn đủ lượt, không tự tính phí và không tiêu số dư trả trước. Ghi số lượt và thời điểm xác minh riêng. Nếu không có đủ bằng chứng, giữ mặc định. Không dùng khóa ứng dụng khác. Không nhập khóa vào lệnh, chat, Git, log hoặc EXPO_PUBLIC.

1. Dùng hai đường dẫn tuyệt đối ngoài repo. Biến môi trường FOODAPP_TRIAL_CONFIG trỏ đến tệp JSON chỉ đọc. FOODAPP_TRIAL_STATE trỏ đến thư mục riêng bền vững, cho phép UID 10001 ghi. Tách tệp cấu hình khỏi thư mục bộ đếm. Không đưa thư mục này vào app Expo.
2. Tệp JSON gồm free_only_verified là true, expires là thời gian Unix theo giây trong tối đa 60 phút, search, routing và ai là số nguyên trần được duyệt, 0 nếu tắt. Chỉ khai báo tomtom_key hoặc account_id và workers_token cho dịch vụ đã xác nhận. Mức trần không lớn hơn 5 Search, 15 Routing và 5 AI. Trường matrix là tùy chọn và mặc định tắt. Chỉ đặt tối đa 2 sau khi xác minh đủ 60 ô miễn phí cho Matrix v2. Mỗi yêu cầu tối đa 30 ô. Sổ cũ thiếu dòng matrix sẽ tắt tính năng này. Giữ nguyên mọi dòng và số lượt cũ khi thêm mục matrix. Giữ nguyên cùng một thư mục trạng thái trong suốt đợt thử.
3. Chỉ khi khởi tạo lần đầu, chạy `docker compose --env-file .env.example -f compose.local.yaml -f compose.trial.yaml -p foodapp-36 run --rm --no-deps --pull never api python -m localapp.trial`. Lệnh tạo limits.db một lần và từ chối ghi đè. Nếu mất tệp, đối chiếu số lượt đã dùng trước khi làm gì thêm. Không khởi tạo lại để lấy thêm lượt.
4. Sau khi xác nhận, chạy `docker compose --env-file .env.example -f compose.local.yaml -f compose.trial.yaml -p foodapp-36 up -d --no-deps --no-build --pull never --wait api`. Kiểm tra trạng thái bằng phiên đăng nhập. Cần chấp thuận từ thiết bị trước khi gửi dữ liệu ra ngoài. Thử địa điểm công cộng và món thử. Tắt bằng lệnh up chỉ dùng compose.local.yaml ở đầu tài liệu. Xác nhận cả ba giá trị features đều false. Không mở cổng mới.
5. Khi cấu hình thiếu, hết giờ, sổ lượt lỗi hoặc không đủ cả tuyến, backend bỏ qua gọi ngoài. Trừ một lượt trước mỗi yêu cầu Routing có đầy đủ điểm dừng, kể cả khi nhà cung cấp trả lỗi. HTTP 401, 402, 403 và 429 từ nhà cung cấp chặn tiếp dịch vụ đó. Không tự thử lại. Trạng thái lưu trong SQLite, kiểm tra cập nhật nguyên tử. Hạn mức cục bộ không thay thế số dư của tài khoản dùng chung.

## Dữ liệu và kiểm thử AI

Prompt food-v1 trong localapp/trial.py chỉ yêu cầu chọn mã R1–R5 và lý do hợp lệ. GLM-4.7-Flash trên Workers AI chỉ nhận dữ liệu món công khai đã giới hạn cùng kiểu sắp xếp và trần giá. Không gửi câu gốc, hội thoại, UID, GPS hay danh sách lưu. Đầu vào giới hạn theo byte, đầu ra tối đa 256 token. Bất kỳ ID, lý do hoặc cấu trúc lạ đều quay về tra cứu cục bộ. Không hiển thị văn bản tự do từ model.

Khi đủ điều kiện cho 5 lượt thật, thử riêng mỗi câu trong hội thoại mới gồm “Gợi ý quán phở”, “Nhà hàng sushi”, “Mì Ý Sốt Bò Bằm dưới 50k”, “Nước lẩu cà chua ở Haidilao Van Hanh Mall” và “Pizza ngon ở đâu”. Ghi nguồn ai hoặc catalog, độ trễ và số ID hợp lệ. Mốc thử đạt khi ít nhất 4/5 lượt có nguồn ai, không hiển thị dữ kiện sai. Không tính mô phỏng hoặc tra cứu thay thế là lượt AI thật.

Theo dõi foodapp_suggestions_total theo source, foodapp_routes_total theo status, foodapp_dependency_requests_total và foodapp_dependency_duration_seconds. Dùng X-Request-ID để đối chiếu lỗi. Không ghi địa chỉ, yêu cầu thô, tên người dùng hay URL nhà cung cấp. Xem thêm [hướng dẫn thử trên điện thoại](../frontend_food_app/LOCAL-EF.md).
