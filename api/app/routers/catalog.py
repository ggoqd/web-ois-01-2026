from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from app import storage
from app.schemas import Club, ClubCreate, ErrorResponse, Room

router = APIRouter(prefix="/api", tags=["Справочники"])

CLUB_NOT_FOUND = {
    404: {
        "model": ErrorResponse,
        "description": "Клуба с таким id нет",
        "content": {"application/json": {"example": {"detail": "Клуб не найден"}}},
    }
}
CLUB_NAME_TAKEN = {
    409: {
        "model": ErrorResponse,
        "description": "Клуб с таким названием уже есть",
        "content": {
            "application/json": {
                "example": {"detail": "Клуб «IT-клуб» уже существует (id=1)"}
            }
        },
    }
}
CLUB_VALIDATION = {
    422: {
        "model": ErrorResponse,
        "description": "Название короче 2 или длиннее 100 символов",
        "content": {
            "application/json": {
                "example": {"detail": "Название должно быть от 2 до 100 символов"}
            }
        },
    }
}
CLUB_ID = Path(description="Идентификатор клуба", ge=1, examples=[1])


def get_club_or_404(club_id: int) -> dict:
    club = storage.CLUBS.get(club_id)
    if club is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Клуб не найден")
    return club


# Чтобы в ответе было «1 мероприятие», а не «1 мероприятий».
def plural_events(count: int) -> str:
    if count % 10 == 1 and count % 100 != 11:
        return "мероприятие"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return "мероприятия"
    return "мероприятий"


def ensure_name_is_free(name: str, exclude_id: int | None = None) -> None:
    # Регистр и пробелы по краям не важны: «IT-клуб» и « it-клуб » — один и тот же клуб.
    twin = storage.find_club_by_name(name, exclude_id=exclude_id)
    if twin is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Клуб «{twin['name']}» уже существует (id={twin['id']})",
        )


@router.get("/clubs", response_model=list[Club], summary="Клубы")
def list_clubs():
    return list(storage.CLUBS.values())


@router.post(
    "/clubs",
    response_model=Club,
    status_code=status.HTTP_201_CREATED,
    responses={409: CLUB_NAME_TAKEN[409], 422: CLUB_VALIDATION[422]},
    summary="Создать клуб",
)
def create_club(payload: ClubCreate):
    """Добавляет клуб в справочник.

    Название обрезается от пробелов по краям и должно быть от 2 до 100 символов.
    Если клуб с таким названием уже есть (без учёта регистра) — ответ `409`.
    """
    ensure_name_is_free(payload.name)
    club = {"id": storage.next_club_id(), "name": payload.name}
    storage.CLUBS[club["id"]] = club
    return club


@router.get(
    "/clubs/{club_id}",
    response_model=Club,
    responses=CLUB_NOT_FOUND,
    summary="Один клуб",
)
def get_club(club_id: Annotated[int, CLUB_ID]):
    return get_club_or_404(club_id)


@router.patch(
    "/clubs/{club_id}",
    response_model=Club,
    responses={**CLUB_NOT_FOUND, **CLUB_NAME_TAKEN, **CLUB_VALIDATION},
    summary="Переименовать клуб",
)
def rename_club(club_id: Annotated[int, CLUB_ID], payload: ClubCreate):
    """Меняет название клуба.

    `404`, если клуба нет; `409`, если название занято другим клубом;
    `422`, если название не проходит проверку длины. Переименование клуба
    в собственное имя (в другом регистре) конфликтом не считается.
    """
    club = get_club_or_404(club_id)
    ensure_name_is_free(payload.name, exclude_id=club_id)
    club["name"] = payload.name
    return club


@router.delete(
    "/clubs/{club_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **CLUB_NOT_FOUND,
        409: {
            "model": ErrorResponse,
            "description": "У клуба есть мероприятия, удалять нельзя",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Нельзя удалить клуб «IT-клуб»: у него 2 мероприятия"
                    }
                }
            },
        },
    },
    summary="Удалить клуб",
)
def delete_club(club_id: Annotated[int, CLUB_ID]):
    """Удаляет клуб.

    Если у клуба есть мероприятия — `409`, и в `detail` написано, сколько их.
    Сначала нужно удалить или перенести мероприятия.
    """
    club = get_club_or_404(club_id)
    events_count = storage.count_events_of_club(club_id)
    if events_count:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Нельзя удалить клуб «{club['name']}»: у него {events_count} "
            f"{plural_events(events_count)}",
        )
    del storage.CLUBS[club_id]


@router.get("/rooms", response_model=list[Room], summary="Аудитории")
def list_rooms():
    return list(storage.ROOMS.values())
