# orders

Service đơn hàng của Online Shop (FastAPI, PostgreSQL). Gọi service shops để trừ tồn kho.

- Image: `ghcr.io/<GITHUB_USER>/orders`
- Cấu hình deploy: repo `online-shop-gitops`, thư mục `environments/dev/orders/`

```bash
docker compose up --build        # cần repo shops nằm cạnh; web: http://localhost:8000, API: http://localhost:8001/docs
pytest -v                        # sau khi pip install -r requirements-dev.txt
```
