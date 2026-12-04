"""Готові відповіді агентів для тестів."""

REQUEST = (
    "Потрібен REST API для оренди: клієнт бачить список доступних речей, "
    "створює замовлення і скасовує його."
)

RESOURCES = {
    "overview": "Ресурси lease і item під /api/v1; читання відкрите, зміни за токеном.",
    "endpoints": [
        {
            "name": "list_items",
            "path": "/api/v1/items",
            "method": "GET",
            "purpose": "Повертає доступні для оренди речі",
            "request_fields": [],
            "success_status": 200,
            "error_statuses": [401, 429],
            "auth_required": True,
        },
        {
            "name": "create_lease",
            "path": "/api/v1/leases",
            "method": "POST",
            "purpose": "Створює замовлення оренди",
            "request_fields": ["item_id: uuid", "days: int"],
            "success_status": 201,
            "error_statuses": [400, 404, 409],
            "auth_required": True,
        },
        {
            "name": "cancel_lease",
            "path": "/api/v1/leases/{id}",
            "method": "DELETE",
            "purpose": "Скасовує замовлення оренди",
            "request_fields": [],
            "success_status": 204,
            "error_statuses": [403, 404],
            "auth_required": True,
        },
    ],
}

ERRORS = {
    "error_model": ["code: string", "message: string", "details: object"],
    "responses": [
        {
            "status": 400,
            "code": "invalid_request",
            "when": "Тіло запиту не проходить валідацію",
            "body": '{"code": "invalid_request", "message": "days must be positive"}',
        },
        {
            "status": 404,
            "code": "lease_not_found",
            "when": "Замовлення з таким id не існує",
            "body": '{"code": "lease_not_found", "message": "lease not found"}',
        },
        {
            "status": 409,
            "code": "item_unavailable",
            "when": "Річ уже орендована",
            "body": '{"code": "item_unavailable", "message": "item is leased"}',
        },
        {
            "status": 403,
            "code": "not_owner",
            "when": "Скасування чужого замовлення",
            "body": '{"code": "not_owner", "message": "only the owner may cancel"}',
        },
    ],
}

SECURITY = {
    "authentication": "Bearer-токен у заголовку Authorization для всіх змін.",
    "rules": [
        {
            "endpoint": "list_items",
            "risk": "low",
            "requirement": "Доступ лише для автентифікованих",
            "control": "Перевірка токена і ліміт 60 запитів за хвилину",
        },
        {
            "endpoint": "create_lease",
            "risk": "medium",
            "requirement": "Клієнт не може орендувати власну річ",
            "control": "Перевірка власника і журнал аудиту",
        },
        {
            "endpoint": "cancel_lease",
            "risk": "high",
            "requirement": "Скасовувати може лише власник замовлення",
            "control": "Перевірка owner_id із токена і журнал аудиту",
        },
    ],
}

KNOWLEDGE = {
    "citations": [
        "[[Теорема CAP#Визначення]]",
        "[[Кінцева узгодженість#Read-your-writes]]",
    ],
    "constraints": [
        "Список речей можна кешувати з кінцевою узгодженістю, замовлення — ні",
        "Запис замовлення має бути read-your-writes для власника",
    ],
}

APPROVE = {"decision": "APPROVE", "findings": []}
REVISE = {
    "decision": "REVISE",
    "findings": [
        {
            "severity": "blocker",
            "endpoint": "create_lease",
            "problem": "Немає відповіді 401",
            "fix": "Додати 401 для простроченого токена",
        }
    ],
}
