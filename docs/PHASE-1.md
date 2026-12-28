# FoodApp • Phase 1 — Môi trường demo và bảo vệ dữ liệu

> **Cập nhật sau khi thử iPhone ngày 20/12/2026** — Hai lượt kiểm tra qua bản SDK 58 tách riêng, 38 yêu cầu nghiệp vụ khớp log Docker, trong đó 5 tuyến thành công. 401 khi thiếu đăng nhập và 400 khi chỉ có một quán là kết quả mong đợi. Phiên dùng HTTPS có mã tạm. LAN trên iPhone chưa được xác nhận. Các kết quả và mô tả Docker cùng bản SDK 54 bên dưới là mốc đo trước lần thử này. Phase 2 dùng Alpine nhiều giai đoạn và một worker Gunicorn với 8 luồng. Xem [hướng dẫn Phase 2](PHASE-2.md).

**Kết quả** — Python và Docker đã qua kiểm tra cục bộ. Mã Axios của ứng dụng đã gọi API trong container và nhận ra khi dịch vụ dừng. Bản demo iOS đã đóng gói Hermes. Kết quả thử trên iPhone được bổ sung ở phần cập nhật bên trên. Chi phí dịch vụ bằng 0đ. Không triển khai cloud hoặc thay đổi tài khoản nhóm.

## 1. Khởi động trên Windows

Dùng PowerShell tại `backend_food_app`. Máy thử dùng Python 3.14, PowerShell 7 và Node 22.20. Trình chạy tạo môi trường Python riêng trong `D:\24C02\FoodApp-local\demo-venv` khi repo nằm dưới `D:\24C02`. Với vị trí khác, mặc định là `.demo-local` trong repo. Có thể truyền `-LocalRoot` để chỉ định thư mục khác. Lần đầu cần tải Flask. Những lần sau dùng lại môi trường nếu requirements không đổi.

```powershell
.\scripts\doctor.ps1
.\scripts\demo.ps1
```

Dòng đầu kiểm tra môi trường và có thể bỏ qua. Dòng sau chạy backend trên loopback. Giữ terminal đó mở. Từ terminal khác có thể kiểm tra như sau.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/health/live
Invoke-RestMethod http://127.0.0.1:5000/health/ready
.\scripts\demo.ps1 -Action Check
```

Trạng thái mong đợi là `live` rồi `ready` cùng `mode=demo`. Dùng Ctrl+C trong terminal đầu để dừng. Đổi cổng bằng `-Port 5010` nếu cổng 5000 đang được dùng. Không dừng tiến trình của ứng dụng khác.

### Thử với iPhone

Chỉ thử trên Wi-Fi riêng tin cậy. Dùng `ipconfig` để tìm IPv4 Wi-Fi của máy Windows. Thay địa chỉ minh họa trong **cả hai** terminal. Dừng server loopback trước khi chuyển sang LAN. Tránh chạy khi ổ hệ thống đang cạn dung lượng.

**Terminal backend**

```powershell
Set-Location 'D:\24C02\CompThinking\projectCTT_009\backend_food_app'
.\scripts\demo.ps1 -BindAddress 192.168.1.20
```

**Terminal mobile**

```powershell
Set-Location 'D:\24C02\CompThinking\projectCTT_009\frontend_food_app'
npm run demo -- 192.168.1.20
```

Trên iPhone, mở `http://192.168.1.20:5000/health/ready` bằng Safari. Khi thấy `ready`, dùng Expo Go tương thích SDK 54 và quét mã QR. Nếu Safari không vào được, kiểm tra địa chỉ IP, quyền truy cập mạng cục bộ, cách ly thiết bị trên Wi-Fi và quy tắc tường lửa mạng riêng. Không mở port ra Internet. Nếu Expo Go báo lệch phiên bản, ghi lại phiên bản và thông báo trước khi cân nhắc nâng SDK.

Xem thêm `frontend_food_app/DEMO.md` để thử cả hai tài khoản, kiểm tra mất mạng và xem các giới hạn. Dừng Expo và Flask bằng Ctrl+C sau buổi thử.

## 2. Thiết kế và giới hạn dữ liệu

```mermaid
flowchart LR
  A["Expo Demo"] --> B["DemoAuthProvider + Axios riêng"]
  B --> C["Flask /api • demo"]
  C --> D["Hai hồ sơ trong RAM"]
  C --> E["6 quán tự tạo"]
  C --> F["core.search + core.itinerary"]
  C --> G["Đường minh họa"]
  H["Expo • live"] --> I["Flask /api • live"]
  I --> J["Firebase Admin"]
  I --> F
  I --> K["TomTom khi chạy live"]
  I --> L["OpenAI nếu cấu hình"]
  M["Kiểm tra trạng thái"] --> N["/health/live và /health/ready"]
```

- Biến tiến trình `FOODAPP_MODE` chọn `demo`, `test` hoặc `live`. Mặc định là live. Không tự chuyển sang demo khi thiếu cấu hình. Script luôn đặt demo, sau đó khôi phục biến môi trường của terminal.
- Demo không đăng ký các route live. Chỉ nhập dữ liệu từ `demo/places.json`, dùng gợi ý cố định và tuyến giả lập. Không gửi GPS tới Flask. Tên đường và quán chỉ để minh họa. Bản đồ nền trên điện thoại có thể cần Internet.
- `POST /api/demo/login` nhận trường `account` với giá trị `an` hoặc `binh`. Dữ liệu công khai cho người có thể tới server demo. Không có mật khẩu. Token demo chỉ dùng trong phiên máy chủ và bộ nhớ client. Đăng xuất xóa token khỏi client. Khởi động lại server đổi token của cả hai hồ sơ. Không dùng môi trường này để chứa thông tin cá nhân.
- `GET /health/live` chỉ kiểm tra tiến trình. `GET /health/ready` kiểm tra dữ liệu và khả năng khởi tạo SDK khi chạy live. Trả 503 khi thiếu điều kiện. Không dùng hai endpoint này để kết luận các dịch vụ từ xa đang online. `/api/chat/status` là thông tin riêng của chatbot.
- Bản live dùng các biến ở `.env.example`, gồm GOOGLE_API_KEY, FIREBASE_DB_URL và đường dẫn file tài khoản dịch vụ qua GOOGLE_APPLICATION_CREDENTIALS hoặc file cục bộ firebase_auth.json. GOOGLE_CLIENT_ID dành cho Google login, TOMTOM_API_KEY cho tìm địa chỉ và định tuyến, OPENAI_API_KEY cho chatbot. Đặt các khóa ở backend. Không đưa khóa vào biến public của Expo. Chưa gọi các nhà cung cấp thật trong Phase 1.
- Chỉ sử dụng UID từ Firebase SDK đã xác minh. Độ lệch giờ cho phép 5 giây. Khi token không hợp lệ trả 401, khi không thể thực hiện xác minh trả 503 trên các route được bảo vệ. Không ghi authorization header, body, tọa độ, tin nhắn hoặc phản hồi nhà cung cấp vào log của các luồng đã sửa.
- Giữ cách tính thứ tự điểm gần nhất và khoảng cách ước tính. Việc xử lý TomTom mất từng chặng trên luồng live vẫn thuộc Phase 3. Chat cũ giữ lịch sử trong RAM, chưa có đồng bộ giữa các worker.

## 3. Chạy và kiểm tra Docker

Image chỉ chứa backend demo. Dockerfile dùng Python 3.13 slim, Gunicorn một worker, UID/GID 10001, health check HTTP và danh sách tệp COPY cụ thể. Compose đặt filesystem chỉ đọc, cấp tmpfs cho /tmp, bỏ Linux capabilities, giới hạn file log và mặc định chỉ mở cổng trên loopback. Dùng cấu hình mẫu để Compose không tự đọc file .env của nhóm.

Từ thư mục backend, chạy các lệnh dưới đây khi Docker Desktop đã sẵn sàng. Nếu Flask chạy trực tiếp trên cổng 5000 thì dừng bằng Ctrl+C trong terminal đó trước khi khởi động Docker.

```powershell
.\scripts\demo.ps1 -Engine Docker -Action Check
.\scripts\demo.ps1 -Engine Docker
docker compose --env-file .env.example ps
docker compose --env-file .env.example exec -T api id
Invoke-RestMethod http://127.0.0.1:5000/health/ready
docker compose --env-file .env.example exec -T api python -c "from pathlib import Path; assert not any(Path(p).exists() for p in ['.env', 'firebase_auth.json', 'data', 'venv', 'routes'])"
```

Sau khi container báo healthy, kiểm tra từ backend bằng Python 3.14 trên máy với Docker Buildx. Nếu ổ C sắp đầy, đặt TEMP và TMP cho terminal ở một thư mục có thể ghi trên ổ D.

```powershell
python -B -m scripts.check_container
```

Lệnh trên kiểm tra quyền chạy và trạng thái container, gửi chuỗi đánh dấu vô hại qua HTTP bên trong container rồi kiểm tra log. Tiếp theo, script đọc từng lớp image và build một bản độc lập từ các file demo cùng file mồi giả lập. Script yêu cầu mọi lớp chỉ chứa đúng 8 đường dẫn tệp ứng dụng dự kiến dưới /app và không chứa chuỗi đánh dấu. Hai bản kiểm tra đều không dùng khóa thật. Kết quả chỉ áp dụng cho các trường hợp đã thử.

Để thử client, ở terminal frontend chạy `npm run demo:check`. Thử ngắt kết nối bằng `docker compose --env-file .env.example stop api` từ backend, sau đó chạy `npm run demo:check -- --offline` từ frontend. Khởi động lại ở backend bằng `docker compose --env-file .env.example start --wait api` và chạy lại phép thử client. Khi hoàn tất buổi demo có thể dùng `.\scripts\demo.ps1 -Engine Docker -Action Stop` từ backend để dừng và gỡ container demo.

Nếu muốn thử iPhone bằng Docker, trên Wi-Fi riêng chạy `.\scripts\demo.ps1 -Engine Docker -BindAddress 192.168.1.20` với IPv4 Wi-Fi thật thay địa chỉ mẫu. Dùng cùng IP ở phía Expo. Với chế độ này, mở đường dẫn theo IP Wi-Fi trên Safari để kiểm tra. `npm run demo:check` luôn thử loopback, vì vậy chỉ chạy lệnh đó khi Docker sử dụng địa chỉ mặc định 127.0.0.1. Muốn quay lại loopback thì chạy lại `.\scripts\demo.ps1 -Engine Docker` mà không truyền IP.

## 4. Bảng kết quả

| Hạng mục | Kết quả thực tế |
|---|---|
| Mốc gốc | Backend main 7987961. Mobile upREADME b570c3c. Cả hai sạch trước khi tạo nhánh codex/foodapp-reliability. |
| Môi trường cũ | Venv cũ tìm Python 3.13 không còn ở đường dẫn đã lưu. Bộ requirements cũ ghim google-crc32c 1.7.1 không có wheel phù hợp máy Python 3.14. Giữ venv cũ và tạo venv riêng. |
| Đo bản gốc | Bản sao chỉ có mã nguồn với các gói cài lại trả 404 tại /health/ready sau 1,716 giây, thiếu cấu hình Firebase. Không có thời gian sẵn sàng hợp lệ để so phần trăm cải thiện. |
| Cài mới | Bản sao sạch trong thư mục riêng trên D, không khóa hoặc dữ liệu nhóm. Tạo venv, cài gói từ cache và chạy kiểm tra trong 13,964 giây. |
| Lần chạy lại | Một lệnh sau cài đặt. Đo riêng từ lúc khởi chạy tiến trình Python đến HTTP ready, dùng các gói trong venv demo. Ba lượt 0,474 / 0,455 / 0,472 giây. Trung vị 0,472 giây. Không gồm PowerShell, Docker, Metro hoặc mạng iPhone. |
| Demo | 200, 400, 401, 404, 503 đúng các trường hợp thử. Tìm “pho” được hai quán. Các tuyến dùng thứ tự mặc định là 1–2–3 và 4–5–6. Không thấy chuỗi đánh dấu trong log đã bắt. |
| Xác thực live | SDK giả lập cho token hợp lệ, thiếu, hết hạn, sai chữ ký, dùng quá sớm và sự cố SDK. Bản sao live cô lập đăng ký 43 route, từ chối danh tính demo và giữ liveness khi readiness lỗi. Chưa kiểm thử Firebase thật. |
| Mã nguồn | pip check, Ruff cho lỗi cú pháp và tên chưa định nghĩa, phân tích cú pháp 49 file JS/JSX, git diff --check ở cả hai repo. Quét theo mẫu trên các file đã thay đổi, không thấy giá trị khớp nhóm mẫu đã kiểm. |
| Expo | Cài sạch bằng npm ci --ignore-scripts trong bản sao trên D, không mang theo dữ liệu thật. Metro đóng gói iOS với 701 mô-đun. Đã xuất cả JavaScript và Hermes (2.353.430 byte). SDK 54 chỉ được kiểm tra đóng gói. Bản chạy trên thiết bị là SDK 58. |
| Docker | Docker Desktop Linux Engine 29.10.2, Compose 5.8.1. Lần chạy đo được 20,91 giây từ lúc gọi script tới khi API sẵn sàng, bao gồm build. Container healthy trên 127.0.0.1:5000, UID/GID 10001, filesystem chỉ đọc, đã bỏ toàn bộ Linux capabilities. |
| Cách ly dữ liệu | Image đang dùng và bản build độc lập có tệp giả đều gồm 10 lớp. Mỗi bản chỉ có 8 tệp dưới /app. Không tìm thấy chuỗi đánh dấu trong cấu hình, lớp image hoặc log đã kiểm tra. |
| Mất kết nối và phục hồi | Client Axios đã thử đúng hai tài khoản qua Docker. Khi dừng container, client nhận ra API mất kết nối. Một lần đo từ lệnh start --wait tới HTTP ready mất 6,54 giây. Client đăng nhập lại, tìm quán, nhận gợi ý, kiểm tra thứ tự tuyến và đăng xuất thành công. Đây là số đo tại máy, chưa phải chỉ số hiệu năng production. |

### Lệnh kiểm tra bổ sung

Với môi trường phát triển có đủ gói trong `requirements-dev.txt`, dùng `python -B -m scripts.check_identity` để kiểm tra biên xác thực bằng SDK giả lập. Venv chỉ dành cho demo không cài Firebase. Trên máy đang dùng có thể chạy `D:\24C02\FoodApp-local\venv\Scripts\python.exe -B -m scripts.check_identity`.

### Giới hạn và hoàn tác

- Cần chủ sở hữu rà soát khóa TomTom từng có trong mã nguồn và các file cấu hình từng xuất hiện trong lịch sử Git. Nếu khóa đã lộ thì thu hồi hoặc thay trước khi chia sẻ. Không xác minh hiệu lực khóa, không sửa lịch sử Git và không thay khóa của nhóm.
- Các biến live đã thay đổi và không có kiểm thử đầu cuối với dịch vụ thật. Chỉ nên thử bản demo tới khi rà xong các quyền và cấu hình. Không đưa các con số đo cục bộ thành cam kết vận hành production.
- Để ngừng sử dụng, dừng tiến trình demo và Expo. Mọi thay đổi hiện nằm ở working tree của hai nhánh riêng. Muốn quay lại mốc cũ, lưu thay đổi của từng repo gồm file mới bằng commit riêng hoặc stash kèm untracked sau khi rà soát, rồi chuyển backend về main và frontend về upREADME. Không dùng reset cứng để hoàn tác.
