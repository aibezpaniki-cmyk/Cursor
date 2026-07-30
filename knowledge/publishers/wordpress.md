# WordPress Publisher

`WordPressPublisher` создаёт посты через REST API:

`POST {base_url}/wp-json/wp/v2/posts`

Auth: Application Password (Basic).

```json
"wordpress": {
  "enabled": true,
  "base_url": "https://example.com",
  "username": "editor",
  "app_password": "xxxx xxxx xxxx xxxx",
  "status": "publish",
  "timeout": 30
}
```
