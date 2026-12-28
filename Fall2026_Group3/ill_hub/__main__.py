"""Command-line entry point for the inter-library loan hub."""

import argparse
import cmd
import shlex
import sys
from getpass import getpass
from pathlib import Path
from sqlite3 import Error as DatabaseError

from ill_hub import ApplicationError, ApplicationService, RequestStatus, Role


def arguments(line, count, usage):
    values = shlex.split(line)
    if len(values) != count:
        raise ValueError(f"用法 {usage}")
    return values


def new_password():
    password = getpass("设置密码：")
    if password != getpass("再次输入密码："):
        raise ValueError("两次输入的密码不一致。")
    return password


def show_request(request):
    print(
        f"申请 {request.id} [{request.status}] 读者 {request.reader_id} 书目 {request.title_id} "
        f"出借馆 {request.lender_library_id} → 取书馆 {request.pickup_library_id}"
    )


class ApplicationShell(cmd.Cmd):
    intro = "馆际互借小枢纽。输入 help 查看命令。"
    prompt = "互借> "
    doc_header = "可用命令（输入 help 命令名可查看用法）"

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.session = None

    def onecmd(self, line):
        try:
            return super().onecmd(line)
        except (ApplicationError, DatabaseError, ValueError) as error:
            print(f"操作失败。{error}")
        except EOFError:
            print("\n操作已取消。")

    def emptyline(self):
        # cmd.Cmd normally repeats the last command when Enter is pressed.
        pass

    def default(self, line):
        print(f"未知命令 {line.split(maxsplit=1)[0]}。输入 help 查看命令。")

    def current_session(self):
        if self.session is None:
            raise ValueError("请先输入 login 用户名 登录。")
        return self.session

    def do_login(self, line):
        """login 用户名  登录为读者或馆员。"""
        (username,) = arguments(line, 1, "login 用户名")
        if self.session is not None:
            raise ValueError("请先输入 logout 退出当前账号。")
        self.session = self.service.login(username, getpass("密码："))
        print(f"已登录 {self.session.username} [{self.session.role}]")

    def do_logout(self, line):
        """logout  退出当前账号。"""
        arguments(line, 0, "logout")
        self.service.logout(self.current_session())
        self.session = None
        print("已退出账号。")

    def do_add_reader(self, line):
        """add_reader 用户名  由馆员登记读者账号。"""
        (username,) = arguments(line, 1, "add_reader 用户名")
        session = self.current_session()
        if session.role != Role.LIBRARIAN:
            raise ValueError("请使用馆员账号登记读者。")
        user = self.service.register_reader(session, username, new_password())
        print(f"已登记读者 {user.id} {user.username}")

    def do_add_library(self, line):
        """add_library 馆名  登记图书馆。"""
        (name,) = arguments(line, 1, 'add_library "馆名"')
        library = self.service.register_library(self.current_session(), name)
        print(f"已登记图书馆 {library.id} {library.name}")

    def do_libraries(self, line):
        """libraries  列出图书馆编号和名称。"""
        arguments(line, 0, "libraries")
        libraries = self.service.list_libraries(self.current_session())
        if not libraries:
            print("暂无图书馆。")
        for library in libraries:
            print(f"{library.id} {library.name}")

    def do_add_title(self, line):
        """add_title 题名 作者 [出版社]  登记书目。含空格的字段用引号包住。"""
        values = shlex.split(line)
        if len(values) not in (2, 3):
            raise ValueError('用法 add_title "题名" "作者" ["出版社"]')
        book = self.service.register_title(self.current_session(), *values)
        print(f"已登记书目 {book.id} 《{book.title}》 {book.author}")

    def do_set_publisher(self, line):
        """set_publisher 书目编号 出版社  补录或修正出版社。"""
        title_id, publisher = arguments(line, 2, 'set_publisher 书目编号 "出版社"')
        book = self.service.set_title_publisher(self.current_session(), int(title_id), publisher)
        print(f"已更新《{book.title}》的出版社为 {book.publisher}。")

    def do_add_copy(self, line):
        """add_copy 书目编号 所属馆编号 [所在馆编号 available|unavailable]  登记复本。"""
        usage = "add_copy 书目编号 所属馆编号 [所在馆编号 available|unavailable]"
        values = shlex.split(line)
        if len(values) not in (2, 4):
            raise ValueError(f"用法 {usage}")
        title_id, owner_id = map(int, values[:2])
        current_id = None
        available = True
        if len(values) == 4:
            current_library, availability = values[2:]
            if availability not in ("available", "unavailable"):
                raise ValueError(f"用法 {usage}")
            current_id = int(current_library)
            available = availability == "available"
        copy = self.service.register_copy(
            self.current_session(),
            title_id,
            owner_id,
            current_library_id=current_id,
            available=available,
        )
        print(f"已登记复本 {copy.id}，所在馆 {copy.current_library_id}")

    def do_search(self, line):
        """search 关键词  按题名或作者查询复本。"""
        (query,) = arguments(line, 1, 'search "关键词"')
        results = self.service.search_catalog(self.current_session(), query)
        if not results:
            print("没有匹配的复本。")
        for result in results:
            location = result.current_library.name if result.current_library else "在途"
            availability = "可借" if result.copy.available else "暂不可借"
            publisher = result.title.publisher or "未登记"
            print(
                f"书目 {result.title.id} 《{result.title.title}》 {result.title.author} "
                f"出版社 {publisher} "
                f"复本 {result.copy.id} 所属馆 {result.owner_library.name} "
                f"({result.owner_library.id}) 所在馆 {location} [{availability}]"
            )

    def do_request(self, line):
        """request 书目编号 出借馆编号 取书馆编号  以读者身份申请馆际互借。"""
        values = arguments(line, 3, "request 书目编号 出借馆编号 取书馆编号")
        title_id, lender_id, pickup_id = map(int, values)
        request = self.service.submit_request(
            self.current_session(),
            title_id,
            lender_id,
            pickup_id,
        )
        show_request(request)

    def do_approve(self, line):
        """approve 申请编号  由馆员批准待审批申请。"""
        (request_id,) = arguments(line, 1, "approve 申请编号")
        request = self.service.review_request(self.current_session(), int(request_id), approve=True)
        show_request(request)

    def do_reject(self, line):
        """reject 申请编号 [理由]  由馆员拒绝待审批申请。"""
        values = shlex.split(line)
        if len(values) not in (1, 2):
            raise ValueError('用法 reject 申请编号 ["理由"]')
        request = self.service.review_request(
            self.current_session(),
            int(values[0]),
            approve=False,
            reason=values[1] if len(values) == 2 else "",
        )
        show_request(request)

    def do_requests(self, line):
        """requests [状态]  列出可访问的申请，可用 requested 或 approved 等状态筛选。"""
        values = shlex.split(line)
        if len(values) > 1:
            raise ValueError("用法 requests [状态]")
        status = RequestStatus(values[0]) if values else None
        requests = self.service.list_requests(self.current_session(), status=status)
        if not requests:
            print("没有符合条件的申请。")
        for request in requests:
            show_request(request)

    def do_progress(self, line):
        """progress 申请编号  查看一笔申请的当前状态和流转记录。"""
        (request_id,) = arguments(line, 1, "progress 申请编号")
        progress = self.service.get_request_progress(self.current_session(), int(request_id))
        show_request(progress.request)
        for event in progress.events:
            print(f"  {event.recorded_at}  {event.status}  {event.detail}")

    def do_join_waitlist(self, line):
        """join_waitlist 书目编号 出借馆编号  加入该出借馆书目的候补队列。"""
        values = arguments(line, 2, "join_waitlist 书目编号 出借馆编号")
        title_id, lender_id = map(int, values)
        entry = self.service.join_waitlist(self.current_session(), title_id, lender_id)
        print(f"候补编号 {entry.id}，读者 {entry.reader_id}")

    def do_waitlist(self, line):
        """waitlist 书目编号 出借馆编号  由馆员查看该资源的候补记录。"""
        values = arguments(line, 2, "waitlist 书目编号 出借馆编号")
        title_id, lender_id = map(int, values)
        entries = self.service.list_waitlist(self.current_session(), title_id, lender_id)
        if not entries:
            print("暂无候补记录。")
        for entry in entries:
            print(f"候补 {entry.id} 读者 {entry.reader_id} [待通知]")

    def do_exit(self, line):
        """exit  退出互借系统。"""
        arguments(line, 0, "exit")
        return True

    def do_EOF(self, line):
        print()
        return True


def main():
    parser = argparse.ArgumentParser(prog="python -m ill_hub", description="馆际互借小枢纽")
    parser.add_argument(
        "--db", type=Path, default=Path("ill_hub.sqlite3"), help="SQLite 数据库文件"
    )
    subcommands = parser.add_subparsers(dest="command")
    bootstrap = subcommands.add_parser("init-admin", help="创建数据库的首个馆员账号")
    bootstrap.add_argument("username", metavar="用户名")
    subcommands.add_parser("shell", help="打开交互命令行")
    args = parser.parse_args()

    try:
        service = ApplicationService(args.db)
        if args.command == "init-admin":
            user = service.create_initial_librarian(args.username, new_password())
            print(f"已创建馆员 {user.id} {user.username}")
        else:
            ApplicationShell(service).cmdloop()
    except (ApplicationError, DatabaseError, OSError, ValueError) as error:
        print(f"操作失败。{error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\n操作已取消。", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
