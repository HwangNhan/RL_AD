# Reward theo outcome (reward_profile_rigaki_goel_v1)

| Outcome | Thành phần | Reward ròng của bước | Kết thúc episode | Nguồn |
|---|---|---|---|---|
| Action thành công (chưa tới goal) | step −1 | −1 | không | hệ số step: Rigaki et al., ICAART 2024 |
| Action thất bại (failure) | step −1 | −1 | không; edge bị chặn tới hết episode | hệ số step: Rigaki; luật chặn edge: quy ước triển khai |
| Tới goal | step −1 + goal +100 | **+99** | có | hệ số goal: Rigaki; giá trị ròng là suy ra |
| Bị phát hiện (detection) | step −1 + detection −50 | **−51** | có | hệ số detection: Rigaki; giá trị ròng là suy ra |
| Action bị mask / không thực hiện | — | 0 | — | quy ước triển khai |
| Dead-end, hết horizon | không cộng thêm | 0 bổ sung | có | quy ước triển khai |

Xác suất mỗi edge: pf, pd ~ U(0; 0,2) lấy một lần cho mỗi manifest, ps = 1 − pf − pd (Goel et al., GECCO 2022, DOI 10.1145/3512290.3528729). Đây là giả định mô phỏng chung, không phải xác suất đo được của từng kỹ thuật AD.
