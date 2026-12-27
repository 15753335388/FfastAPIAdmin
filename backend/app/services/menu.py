"""菜单管理业务规则：类型与父级约束、路径唯一、成环校验与按权限过滤菜单树。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.models.menu import Menu
from app.models.user import User
from app.repositories.menu import MenuRepository
from app.repositories.permission import PermissionRepository
from app.schemas.menu import MenuCreate, MenuOut, MenuUpdate
from app.services.common import commit_or_conflict


class MenuService:
    """菜单服务；写方法自行提交事务。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.menus = MenuRepository(session)
        self.permissions = PermissionRepository(session)

    @staticmethod
    def _build_tree(items: list[Menu]) -> list[MenuOut]:
        nodes = {item.id: MenuOut.model_validate(item) for item in items}
        roots: list[MenuOut] = []
        for item in items:
            node = nodes[item.id]
            if item.parent_id is not None and item.parent_id in nodes:
                nodes[item.parent_id].children.append(node)
            else:
                roots.append(node)

        def sort_recursive(children: list[MenuOut]) -> None:
            children.sort(key=lambda node: (node.sort, node.id))
            for child in children:
                sort_recursive(child.children)

        sort_recursive(roots)
        return roots

    async def list_tree(self) -> list[MenuOut]:
        """返回完整菜单树（含停用节点）。"""
        return self._build_tree(await self.menus.list_all())

    async def list_my_tree(self, actor: User) -> list[MenuOut]:
        """按当前用户权限过滤启用菜单：无权限节点及其子树不返回，空目录隐藏。"""
        tree = await self.list_tree()
        owned_codes = set(actor.permission_codes)

        def allowed(code: str | None) -> bool:
            if actor.is_superuser or code is None:
                return True
            return code in owned_codes

        def filter_nodes(nodes: list[MenuOut]) -> list[MenuOut]:
            result: list[MenuOut] = []
            for node in nodes:
                if not node.is_enabled:
                    continue
                if node.permission_code and not allowed(node.permission_code):
                    continue
                if node.type == "dir":
                    children = filter_nodes(node.children)
                    if children:
                        result.append(node.model_copy(update={"children": children}))
                elif node.type == "menu":
                    children = filter_nodes(node.children)
                    result.append(node.model_copy(update={"children": children}))
                elif node.type == "button":
                    result.append(node.model_copy(update={"children": []}))
            return result

        return filter_nodes(tree)

    async def get_menu(self, menu_id: int) -> Menu:
        menu = await self.menus.get_by_id(menu_id)
        if menu is None:
            raise AppError(ErrorCode.NOT_FOUND, "菜单不存在", status_code=404)
        return menu

    async def _validate(
        self,
        *,
        parent_id: int | None,
        menu_type: str,
        path: str | None,
        component: str | None,
        permission_code: str | None,
        self_id: int | None = None,
    ) -> None:
        if parent_id is None:
            if menu_type == "button":
                raise AppError(ErrorCode.BAD_REQUEST, "按钮必须挂在菜单下", status_code=400)
        else:
            if self_id is not None and parent_id == self_id:
                raise AppError(ErrorCode.BAD_REQUEST, "上级菜单不能是自己", status_code=400)
            parent = await self.menus.get_by_id(parent_id)
            if parent is None:
                raise AppError(ErrorCode.BAD_REQUEST, "上级菜单不存在", status_code=400)
            if menu_type == "button":
                if parent.type != "menu":
                    raise AppError(ErrorCode.BAD_REQUEST, "按钮的上级必须是菜单", status_code=400)
            elif parent.type != "dir":
                raise AppError(ErrorCode.BAD_REQUEST, "目录或菜单的上级必须是目录", status_code=400)
            if self_id is not None:
                descendants = await self.menus.get_descendant_ids(self_id)
                if parent_id in descendants:
                    raise AppError(
                        ErrorCode.BAD_REQUEST, "上级菜单不能是自己的下级菜单", status_code=400
                    )

        if menu_type == "dir":
            if not path:
                raise AppError(ErrorCode.BAD_REQUEST, "目录必须填写路由路径", status_code=400)
            if component:
                raise AppError(ErrorCode.BAD_REQUEST, "目录不能设置组件", status_code=400)
        elif menu_type == "menu":
            if not path:
                raise AppError(ErrorCode.BAD_REQUEST, "菜单必须填写路由路径", status_code=400)
            if not component:
                raise AppError(ErrorCode.BAD_REQUEST, "菜单必须填写组件", status_code=400)
        else:
            if not permission_code:
                raise AppError(ErrorCode.BAD_REQUEST, "按钮必须关联权限码", status_code=400)
            if path or component:
                raise AppError(ErrorCode.BAD_REQUEST, "按钮不能设置路由路径或组件", status_code=400)

        if path is not None and await self.menus.path_exists(path, exclude_id=self_id):
            raise AppError(ErrorCode.CONFLICT, "路由路径已存在", status_code=409)
        if permission_code and not await self.permissions.code_exists(permission_code):
            raise AppError(ErrorCode.BAD_REQUEST, "权限码不存在", status_code=400)

    async def create_menu(self, payload: MenuCreate) -> Menu:
        await self._validate(
            parent_id=payload.parent_id,
            menu_type=payload.type,
            path=payload.path,
            component=payload.component,
            permission_code=payload.permission_code,
        )
        menu = Menu(
            parent_id=payload.parent_id,
            name=payload.name,
            type=payload.type,
            path=payload.path,
            component=payload.component,
            permission_code=payload.permission_code,
            icon=payload.icon,
            sort=payload.sort,
            is_enabled=payload.is_enabled,
            is_visible=payload.is_visible,
            is_builtin=False,
            description=payload.description,
        )
        await self.menus.add(menu)
        await commit_or_conflict(self.session, "路由路径已存在")
        return await self.get_menu(menu.id)

    async def update_menu(self, menu_id: int, payload: MenuUpdate) -> Menu:
        target = await self.get_menu(menu_id)
        data = payload.model_dump(exclude_unset=True)

        final_type = data.get("type", target.type)
        final_path = data["path"] if "path" in data else target.path
        final_component = data["component"] if "component" in data else target.component
        final_permission = (
            data["permission_code"] if "permission_code" in data else target.permission_code
        )
        final_parent = data["parent_id"] if "parent_id" in data else target.parent_id

        if final_type != target.type and await self.menus.count_children(target.id) > 0:
            raise AppError(ErrorCode.BAD_REQUEST, "存在子菜单时不能修改类型", status_code=400)

        await self._validate(
            parent_id=final_parent,
            menu_type=final_type,
            path=final_path,
            component=final_component,
            permission_code=final_permission,
            self_id=target.id,
        )
        for field, value in data.items():
            setattr(target, field, value)
        await commit_or_conflict(self.session, "路由路径已存在")
        return await self.get_menu(target.id)

    async def delete_menu(self, menu_id: int) -> None:
        target = await self.get_menu(menu_id)
        if target.is_builtin:
            raise AppError(ErrorCode.CONFLICT, "内置菜单不可删除", status_code=409)
        if await self.menus.count_children(menu_id) > 0:
            raise AppError(ErrorCode.CONFLICT, "存在子菜单，请先删除子菜单", status_code=409)
        rowcount = await self.menus.delete_by_id(menu_id)
        if rowcount == 0:
            await self.session.rollback()
            raise AppError(ErrorCode.NOT_FOUND, "菜单不存在", status_code=404)
        await commit_or_conflict(self.session, "菜单删除失败，请稍后重试")
