# FoodApp Phase 3 · Quan sát và phục hồi trên laptop

Mục tiêu là giữ thứ tự điểm dừng khi chỉ đường bị lỗi, phân biệt mất dịch vụ với sai phiên đăng nhập và đo phục hồi bằng một yêu cầu nghiệp vụ mới. Toàn bộ kịch bản dùng Docker và dữ liệu giả lập, chi phí dịch vụ 0đ.

## Chạy lại trên Windows

Cần Docker Compose v2 có profiles, Python 3.13 hoặc 3.14 và PowerShell. Thực hiện trong thư mục backend. Cấu hình mặc định tại máy này dùng D:\24C02\FoodApp-local\phase-3. Ở nơi khác có thể đặt FOODAPP_P3_WORK tới thư mục riêng ngoài Git. Các script vận hành chỉ dùng thư viện chuẩn Python trên máy chủ. Backend được build từ danh sách tệp cho phép. Lần đầu cần mạng để tải gói và image công khai.

```powershell
.\scripts\observe.ps1 -Action Check -Profile Full
.\scripts\observe.ps1 -Action Start -Profile Full
.\scripts\incident.ps1 -Scenario All
.\scripts\observe.ps1 -Action Stop
```

Chọn Light cho API và máy chủ giả, Monitor để thêm Prometheus, Full để thêm Grafana. Dừng trước khi giảm cấu hình. Stop chỉ gỡ project foodapp-phase3, giữ volume metrics. Không chạy diễn tập đồng thời. Mỗi bài có bước trả bộ giả lập về bình thường. Nếu đóng terminal giữa chừng, mở lại stack và dùng Recover.

- [API demo](http://127.0.0.1:15530/health/ready) chỉ nghe trên laptop. Chặng đường và gợi ý đều là mẫu. Không nhập dữ liệu cá nhân.
- [Prometheus](http://127.0.0.1:19090/alerts) kiểm tra mỗi 5 giây. Exporter nằm trong mạng Docker tại api:9100. Registry và cửa sổ cảnh báo dùng chung một worker Gunicorn, tám luồng. Cần thiết kế lại trước khi tăng worker.
- [Dashboard](http://127.0.0.1:13000/d/foodapp-ops) dùng tài khoản admin, mật khẩu sinh trong grafana-password.txt dưới thư mục thử. Chỉ xem tại máy. Không gửi file này trong báo cáo. Dữ liệu Grafana tạm thời. Prometheus lưu tối đa 24 giờ hoặc 256 MB khối TSDB, WAL và bộ nhớ đệm có thể dùng thêm dung lượng. Log Docker xoay vòng 2 tệp × 5 MB mỗi dịch vụ.

## Trình diễn trong năm phút

1. Mở Full, xác nhận target up và xem khung 5 phút gần nhất.
2. Chạy `./scripts/incident.ps1 -Scenario TomTomPartial`. Bài thử xác minh hai tài khoản, lần lượt yêu cầu ba tuyến mất chặng hai rồi tự phục hồi. Xem tỷ lệ tuyến thiếu tăng ngay cả khi HTTP 5xx không tăng.
3. Trong tệp runs/*-incidents/incidents.json, sao chép một mã S1. Dùng `./scripts/trace.ps1 -RequestId <mã>` trước khi container bị thay. Trong ứng dụng, nhấn giữ mã để sao chép. Muốn thao tác thủ công, dùng EnablePartial rồi Recover trong cùng project. Không mở mạng công cộng.
4. Kiểm tra tuyến mới đủ ba điểm và cảnh báo hết sau cửa sổ 30 giây. Xem [runbook chỉ đường](runbooks/tomtom-partial.md) và [runbook phục hồi](runbooks/release-recovery.md).
5. Dùng Stop khi kết thúc. Không mở tunnel hoặc nhập tài khoản thật. Kiểm tra iPhone là bước riêng.

## Kiểm tra và diễn giải

Hợp đồng v2 được chọn bằng X-FoodApp-Contract bằng 2. Chặng từ vị trí xuất phát chỉ được tính khi có has_origin. API cũ được đọc ở chế độ chưa xác minh và ẩn đường. Client v1 gọi backend mới nhận 503 khi thiếu chặng. Tuyến bình thường v1 giữ nguyên. Bản thử dùng dịch vụ HTTP nội bộ, truy cập qua tệp lab.py chỉ được gắn vào Compose Phase 3. Fixture đọc trạng thái qua docker exec. Không có endpoint đổi lỗi.

Lệnh `./scripts/benchmark.ps1 -Runs 3 -Requests 30` đo bản mới ở Light. Hai client, mỗi lượt hai chặng, máy chủ giả đợi 3 giây rồi trả 504 cho từng GET. Hai lượt làm nóng được loại riêng. Phân vị lấy theo thứ hạng làm tròn lên trên mẫu gốc. Bản cũ dùng -Arm before với baseline-compose.yaml và bản sao đóng băng ở thư mục thử trên máy này, khi stack mới đã dừng. Hai phép đo đều dùng một worker, tám luồng và cùng fixture. Không dùng kết quả này làm cam kết độ trễ ngoài thực tế.

Để kiểm tra đầy đủ, đặt FOODAPP_RELEASE_LAB bằng phase3 và FOODAPP_WORK tới thư mục Phase 3 và thêm công cụ Gitleaks, actionlint, Trivy vào PATH. Cài requirements-dev.txt trong venv riêng. Chạy `./scripts/verify.ps1`, `./scripts/drill.ps1 -Scenario ContractMismatch` rồi `./scripts/phase3.ps1 -Entry rehearse.py` với bản A đã lưu. Chỉ rehearsal sử dụng cổng 15532–15533. Không gọi trực tiếp lệnh phát hành Phase 2 trên môi trường đang chạy. Xem workflow backend để chạy lại promtool. Các bản bundle iOS chỉ kiểm tra đóng gói JavaScript.

Thử nghiệm circuit breaker được giới hạn ở test. Với lỗi liên tiếp mỗi giây, nó giảm 10 lần gọi thử còn 3 nhưng cũng chặn thử lại ngay khi dịch vụ phục hồi ở giây thứ 10 cho đến giây 32. Giữ giới hạn thời gian và một lượt thử lại cho lỗi GET tạm thời. Không dùng circuit breaker cho bản demo này. Lời gọi quá hạn có thể tiếp tục ở luồng nền đến khi thư viện trả về. Nhóm luồng giới hạn tám việc đang chạy.
