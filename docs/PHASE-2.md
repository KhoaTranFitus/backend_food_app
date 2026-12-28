# FoodApp · Kiểm tra và phát hành demo tại máy

Phase 2 bảo vệ luồng chọn quán, tạo tuyến và đọc kết quả trên bản đồ. Các lệnh tổng hợp sau chạy từ `backend_food_app`. Dùng hai bản sao cùng cấp, thư mục mobile là `../frontend_food_app`. Không cần tài khoản Firebase, mã API, dữ liệu thật hoặc GitHub token.

## Chuẩn bị

Dùng Docker Desktop ở chế độ Linux, PowerShell 7, Python 3.13 hoặc 3.14, Node 22.20 và npm. Đặt Gitleaks 8.30.1, actionlint 1.7.12 và Trivy 0.77.0 đã xác minh vào PATH hoặc `tools` dưới thư mục làm việc. Mỗi workflow mô tả cách lấy công cụ trên Linux. Máy thử dùng công cụ riêng ở D. Trên máy mới tạo môi trường như sau.

```powershell
$env:FOODAPP_WORK = Join-Path (Get-Location) '.phase2'
python -m venv "$env:FOODAPP_WORK\venv"
& "$env:FOODAPP_WORK\venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
```

Trên laptop đã chuẩn bị sẵn, để biến FOODAPP_WORK trống để dùng `D:\24C02\FoodApp-local\phase-2`, hoặc đặt đúng đường dẫn đó. Giữ cùng thư mục cho mọi lệnh để đọc cùng manifest và lịch sử. Không dùng chung thư mục giữa các dự án.

## Kiểm tra

```powershell
.\scripts\verify.ps1 -FrontendPath ..\frontend_food_app
.\scripts\drill.ps1 -Scenario ContractMismatch
```

Verify tạo bản sao riêng từ source đã theo dõi và tệp mới chưa bị Git bỏ qua. Chỉ đưa vào tệp mã, hợp đồng và cấu hình cần thiết theo danh sách trong `scripts/p2lib.py`. Bỏ dữ liệu, assets, môi trường Python và node_modules. Mục tiêu là demo cô lập. Không dùng kết quả này để kết luận toàn bộ lịch sử Git hoặc bản sản phẩm đã sạch bí mật.

1. So sánh tám JSON trong `contracts/v1` giữa hai repo. Gitleaks quét có che nội dung, actionlint kiểm tra workflow.
2. Kiểm tra pip, Ruff, Pytest, identity mock và demo offline. Unit test chặn mạng thật. Bộ test ứng dụng giả lập backend ngoài và vị trí.
3. Cài frontend từ lockfile trong bản sao tạm. Chạy ESLint, Jest và xuất hai bundle iOS demo. App sản phẩm vẫn ở SDK 54. Bản SDK 58 dùng lockfile riêng tại `tools/ios58`.
4. Build một image demo, kiểm tra tại cổng loopback tạm, ba lần thử kết nối chờ, 11 bước API, lớp image, quyền container, log và Trivy. Dừng container kiểm tra khi xong. Không đẩy image ra ngoài.
5. Lưu `runs/<mốc UTC>-verify/`, gồm log theo bước, JUnit XML, kết quả Trivy, image ID và thông tin hai repo. Chỉ ghi `verified.json` khi các bước thành công. Không dùng lại kết quả cũ nếu lần mới lỗi. SHA của HEAD có thể khác nội dung đang thử. Trường dirty và dấu vân tay source phân biệt bản chưa commit.

Lệnh ContractMismatch đổi `route_coordinates` trong bản sao tạm, kiểm tra bước đối chiếu và Jest đều phát hiện lỗi. Xem `expected-failure.log` và `restored.log`. Mẫu chuẩn không bị đổi.

## Thử chuyển phiên bản

Hai project Compose là `foodapp-phase2` trên `127.0.0.1:15500` và `foodapp-phase2-check` trên `127.0.0.1:15501`. Không dùng cổng 5000 của Phase 1. Không chạy hai lệnh chuyển phiên bản đồng thời.

Nếu chưa có phiên bản ổn định, chạy verify rồi release để tạo bản A. Sau thay đổi hợp lệ, chạy verify lại để tạo B với ID khác. Trên máy đã có A và B khác nhau, thực hiện theo thứ tự sau.

```powershell
.\scripts\drill.ps1 -Scenario NotReady
.\scripts\drill.ps1 -Scenario AfterSwitch
.\scripts\release.ps1
.\scripts\rollback.ps1 -Previous
```

- **NotReady** gắn danh sách rỗng trong ứng viên, yêu cầu nhận đúng 503, xác minh ID container A vẫn nguyên và tạo tuyến trên A.
- **AfterSwitch** kiểm tra B bình thường trên cổng ứng viên. Sau khi chuyển sang B, chỉ lần thử này đổi tên quán trong fixture hợp lệ. Tìm kiếm theo danh mục vẫn trả hai kết quả với tên sai. Readiness vẫn trả 200. Bài thử nghiệp vụ thất bại, công cụ tự đưa A trở lại và đăng nhập mới để xác minh cả hai tuyến.
- **Release** dùng bản đã kiểm tra gần nhất. Có thể chỉ định `-Manifest` với đường dẫn tới manifest đã xác minh. Mỗi lần đổi đều đối chiếu image ID, không build lại. Dịch vụ có thể ngắt ngắn.
- **Rollback** sử dụng phiên bản trước trong `stable.json`. Phiên đăng nhập trong RAM mất khi container thay đổi. Không có migration cơ sở dữ liệu trong demo.

Xem `release.json`, `readiness.json` trong từng thư mục của `runs`. Khoảng thăm dò dự kiến 250 ms cộng thời gian chờ HTTP. Tổng khoảng chưa sẵn sàng là ước tính, không đo chất lượng mọi request. Thời gian phục hồi tính từ lúc phát hiện lỗi nghiệp vụ tới khi xác minh lại A. Mốc mục tiêu dưới 60 giây khi image có sẵn.

Nếu quá trình bị ngắt giữa chừng, xem `pending.json`, `switch.lock` và `docker compose ls` trước khi thao tác. Kiểm tra PID giữ khóa và image đang chạy, không xóa dấu trạng thái khi tiến trình còn hoạt động. Giữ cả hai image. Không dùng docker system prune. Tránh công khai báo cáo thô vì chúng có thể chứa đường dẫn trên máy.

## Phạm vi CI

Mỗi workflow tự chạy trong repo của mình sau khi được phép đưa lên GitHub. Không cần token đọc repo còn lại. Chạy local kiểm tra chéo hai bản hợp đồng. Release ở laptop do người dùng kích hoạt. Không triển khai lên cloud, phát hành App Store hoặc tự mở tunnel.

Dùng `python -m pytest -q` và `python -m scripts.check_container --container foodapp-phase2-api-1` để chạy riêng backend. Ở frontend dùng `npm ci --ignore-scripts` trong bản sao sạch rồi chạy `npm run lint`, `npm test`. Để thử 11 bước trên laptop, đặt `$env:FOODAPP_PORT='15500'` trong PowerShell và chạy `npm run demo:accept` từ frontend khi bản ổn định đang chạy. Các mã 401 và 400 ở hai bài thử lỗi là kết quả mong đợi.
