"""
lib/silo.py signIn(): the sign-in card (PM4K's PIN window): the server's name and address, a username and password, and
Silo's sign-in code and link, until a password sign-in works or someone approves the code.
"""

import json
import os
import xml.etree.ElementTree as ET
from collections import deque
from unittest import mock

import requests
from kodienv import ENV
from plexnet import plexapp
from plexnet import util as pnUtil
from silonet import auth
from silonet.client import Credentials, DeviceIdentity, SiloClient
from silonet.discovery import Found

from lib import providers, silo
from lib.windows import optionsdialog
from lib.windows import silosignin as signin

from .base import KodiTestCase, fixture, make_engine
from .silonet_fakes import FakeResponse, FakeSession, problem
from .test_silonet_auth import TOKENS, polled, started

DEVICE = DeviceIdentity("dev1", "Living room", "kodi", "0.4.4")
# what the card asks first (silonet.server_info.loginOptions): branding and auth providers
OPTIONS = (
    FakeResponse(
        200,
        {"server_name": "Silo", "login_subtitle": "Sign in with an existing account."},
    ),
    FakeResponse(200, {"password_login": True}),
)
NO_PASSWORDS = (OPTIONS[0], FakeResponse(200, {"password_login": False}))


def pinWindow():
    window = signin.PinLoginWindow.__new__(signin.PinLoginWindow)
    window._closing = False
    window._winID = None
    window.windowId = 13001
    window.abort = False
    window.closed = False
    window.setFocusId = lambda controlID: setattr(window, "focused", controlID)

    def doClose(**kw):
        window.closed = True
        window._closing = True
        window.isOpen = False

    window.doClose = doClose
    return window


def typed(window, username, password):
    """Once the card shows its code, the user types a username and password and presses Sign in."""
    setCode = window.setCode

    def showCode(code):
        setCode(code)
        ENV.dialog_answers.extend([username, password])
        for control in (window.USERNAME_ID, window.PASSWORD_ID, window.SIGN_IN_ID):
            window.onClick(control)

    window.setCode = showCode
    return window


class SiloSignInTest(KodiTestCase):
    def signIn(self, session, window):
        client = SiloClient(
            "http://silo.lan:8090", DEVICE, Credentials(), session=session
        )
        with mock.patch.object(signin.PinLoginWindow, "create", return_value=window):
            return silo.signIn(client, "http://silo.lan:8090")

    def test_qr_image_is_a_png_in_the_add_ons_profile_folder(self):
        # not Kodi's temp folder: on the user's box Kodi wouldn't load any image from there ("Direct texture file loading
        # failed", a known-good PNG too); from the add-on's own folders it does
        path = signin.qrImage("http://silo.lan:8090/4821-7730?code=4821-7730")

        self.assertEqual(os.path.dirname(path), os.path.join(silo.util.PROFILE, "qr"))
        with open(path, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_a_new_code_replaces_the_old_qr_image(self):
        first = signin.qrImage("http://silo.lan:8090/4821-7730?code=4821-7730")

        second = signin.qrImage("http://silo.lan:8090/1111-2222?code=1111-2222")

        # a new name each time: Kodi caches an image by its path
        self.assertNotEqual(first, second)
        self.assertFalse(os.path.exists(first))
        self.assertTrue(os.path.exists(second))

    def test_the_card_shows_the_codes_qr(self):
        window = pinWindow()
        code = auth.DeviceCode(started().json())

        window.setCode(code)

        self.assertEqual(
            ENV.window_props[13001].get("qr"),
            signin.qrImage(code.verificationUriComplete),
        )

    def test_code_window_shows_spaced_code_and_link(self):
        window = pinWindow()

        window.setCode(auth.DeviceCode(started().json()))

        props = ENV.window_props[13001]
        self.assertEqual(props.get("pin"), "4821 7730")
        self.assertIn("http://silo.lan:8090/activate", props.get("instructions"))

    def test_approved_sign_in_returns_the_session(self):
        window = pinWindow()

        result = self.signIn(
            FakeSession(*OPTIONS, started(), polled("approved", tokens=TOKENS)), window
        )

        self.assertEqual(result.status, "approved")
        self.assertEqual(result.accessToken, "A1")
        self.assertEqual(ENV.window_props[13001].get("pin"), "4821 7730")
        self.assertTrue(window.closed)

    def test_back_returns_none_and_cancels(self):
        window = pinWindow()
        window.abort = True
        session = FakeSession(
            *OPTIONS, started(), FakeResponse(200, {"status": "canceled"})
        )

        self.assertIsNone(self.signIn(session, window))

        self.assertTrue(session.calls[-1]["url"].endswith("/api/v2/auth/device/cancel"))
        self.assertTrue(window.closed)

    def test_refused_sign_in_tells_the_user(self):
        with mock.patch.object(silo.util, "messageDialog") as dialog:
            result = self.signIn(
                FakeSession(*OPTIONS, started(), polled("denied")), pinWindow()
            )

        self.assertIsNone(result)
        dialog.assert_called_once()
        self.assertIn("refused", dialog.call_args[0][1])

    def test_the_card_shows_the_server_and_the_last_username(self):
        ENV.settings["silo_username"] = "jordan"
        window = pinWindow()
        window.abort = True

        self.signIn(
            FakeSession(*OPTIONS, started(), FakeResponse(200, {"status": "canceled"})),
            window,
        )

        props = ENV.window_props[13001]
        self.assertEqual(
            (
                props.get("server.name"),
                props.get("subtitle"),
                props.get("address"),
                props.get("username"),
            ),
            (
                "Silo",
                "Sign in with an existing account.",
                "http://silo.lan:8090",
                "jordan",
            ),
        )
        self.assertEqual(props.get("password.enabled"), "1")
        self.assertEqual(
            (props.get("label.password.heading"), props.get("label.phone")),
            ("Sign in with your password", "Use your phone instead"),
        )

    def test_typing_the_password_shows_dots(self):
        window = pinWindow()
        ENV.dialog_answers = deque(["pw"])

        window.onClick(window.PASSWORD_ID)

        self.assertEqual(window.password, "pw")
        self.assertEqual(
            ENV.window_props[13001].get("password"), "\N{BULLET}\N{BULLET}"
        )

    def test_password_sign_in_returns_the_session(self):
        window = typed(pinWindow(), "jordan", "pw")
        session = FakeSession(
            *OPTIONS,
            started(),
            FakeResponse(200, TOKENS),
            FakeResponse(200, {"status": "canceled"}),
        )

        result = self.signIn(session, window)

        self.assertEqual(
            (result.status, result.accessToken, result.profileId),
            ("approved", "A1", None),
        )
        login = session.calls[3]
        self.assertTrue(login["url"].endswith("/api/v2/auth/login"))
        self.assertEqual(login["json"], {"username": "jordan", "password": "pw"})
        # the phone code it no longer needs is withdrawn
        self.assertTrue(session.calls[-1]["url"].endswith("/api/v2/auth/device/cancel"))
        self.assertEqual(ENV.settings.get("silo_username"), "jordan")
        self.assertNotIn("pw", ENV.settings.values())
        self.assertTrue(window.closed)

    def test_a_wrong_password_keeps_the_card_open(self):
        window = typed(pinWindow(), "jordan", "bad")
        session = FakeSession(
            *OPTIONS,
            started(),
            problem(401, "invalid_credentials"),
            polled("approved", tokens=TOKENS),
        )

        result = self.signIn(session, window)

        # the card stayed open: the code was still approved on a phone afterwards
        self.assertEqual(result.status, "approved")
        props = ENV.window_props[13001]
        self.assertIn("Wrong username or password", props.get("error"))
        self.assertEqual(
            (window.username, window.password, props.get("password")),
            ("jordan", "", ""),
        )
        self.assertNotIn("silo_username", ENV.settings)

    def test_change_asks_for_another_server(self):
        window = pinWindow()
        setCode = window.setCode

        def showCode(code):
            setCode(code)
            window.onClick(window.CHANGE_ID)

        window.setCode = showCode
        session = FakeSession(
            *OPTIONS, started(), FakeResponse(200, {"status": "canceled"})
        )

        self.assertIs(self.signIn(session, window), silo.CHANGE)
        self.assertTrue(session.calls[-1]["url"].endswith("/api/v2/auth/device/cancel"))
        self.assertTrue(window.closed)

    def test_an_unreachable_server_says_so_with_change_focused(self):
        window = pinWindow()
        window.abort = True
        session = FakeSession()
        client = SiloClient(
            "http://silo.lan:8090", DEVICE, Credentials(), session=session
        )

        with mock.patch.object(signin.PinLoginWindow, "create", return_value=window):
            self.assertIsNone(
                silo.signIn(client, "http://silo.lan:8090", reachable=False)
            )

        props = ENV.window_props[13001]
        self.assertIn(
            "Could not reach a Silo server at http://silo.lan:8090", props.get("error")
        )
        self.assertEqual(
            (window.focused, props.get("password.enabled")), (window.CHANGE_ID, "")
        )
        self.assertEqual(
            session.calls, []
        )  # nothing asked of a server that isn't there
        self.assertTrue(window.closed)

    def test_typing_again_clears_the_last_error(self):
        window = pinWindow()
        window.showError("Wrong username or password.")
        ENV.dialog_answers = deque(["jordan"])

        window.onClick(window.USERNAME_ID)

        self.assertEqual(ENV.window_props[13001].get("error"), "")

    def test_signing_in_again_clears_the_last_error(self):
        window = pinWindow()
        window.showError("Wrong username or password.")

        window.onClick(window.SIGN_IN_ID)

        self.assertEqual(ENV.window_props[13001].get("error"), "")

    def test_a_server_without_password_sign_in_focuses_change(self):
        window = pinWindow()
        window.abort = True

        self.signIn(
            FakeSession(
                *NO_PASSWORDS, started(), FakeResponse(200, {"status": "canceled"})
            ),
            window,
        )

        # the username field it would start on is hidden: Change is the card's one button then
        self.assertEqual(
            (window.focused, ENV.window_props[13001].get("password.enabled")),
            (window.CHANGE_ID, ""),
        )

    def test_too_many_attempts_says_so(self):
        window = typed(pinWindow(), "jordan", "pw")
        session = FakeSession(
            *OPTIONS,
            started(),
            problem(429, "rate_limit_exceeded", headers={"Retry-After": "30"}),
            polled("denied"),
        )

        with mock.patch.object(silo.util, "messageDialog"):
            self.signIn(session, window)

        self.assertIn("Too many sign-in attempts", ENV.window_props[13001].get("error"))

    def test_close_signal_stops_sign_in_polling_immediately(self):
        window = pinWindow()
        window.isOpen = True
        orig_setCode = window.setCode

        def close_on_code(code):
            orig_setCode(code)
            window.onCloseSignal()

        window.setCode = close_on_code
        session = FakeSession(
            *OPTIONS, started(), FakeResponse(200, {"status": "canceled"})
        )

        self.assertIsNone(self.signIn(session, window))

        self.assertTrue(window.abort)
        self.assertTrue(window.closed)
        self.assertEqual(ENV.waits, [])
        self.assertFalse(
            any(c["url"].endswith("/api/v2/auth/device/poll") for c in session.calls)
        )
        self.assertTrue(session.calls[-1]["url"].endswith("/api/v2/auth/device/cancel"))

    def test_do_close_without_abort_stops_sign_in_polling_immediately(self):
        window = pinWindow()
        window.isOpen = True
        orig_setCode = window.setCode

        def close_on_code(code):
            orig_setCode(code)
            window.doClose()

        window.setCode = close_on_code
        session = FakeSession(
            *OPTIONS, started(), FakeResponse(200, {"status": "canceled"})
        )

        self.assertIsNone(self.signIn(session, window))

        self.assertFalse(window.abort)
        self.assertTrue(window.closed)
        self.assertEqual(ENV.waits, [])
        self.assertFalse(
            any(c["url"].endswith("/api/v2/auth/device/poll") for c in session.calls)
        )
        self.assertTrue(session.calls[-1]["url"].endswith("/api/v2/auth/device/cancel"))

    def test_set_options_clears_previous_device_code_and_qr(self):
        from silonet.server_info import LoginOptions

        window = pinWindow()
        window.setCode(auth.DeviceCode(started().json()))
        props = ENV.window_props[13001]
        self.assertTrue(props.get("pin"))
        self.assertTrue(props.get("qr"))
        self.assertTrue(props.get("instructions"))

        window.setOptions(
            LoginOptions("Other Silo", "", False), "http://other.lan:8090", ""
        )

        self.assertEqual(props.get("pin"), "")
        self.assertEqual(props.get("qr"), "")
        self.assertEqual(props.get("instructions"), "")


def probeAnswers(server_id="srv-1", name="Silo"):
    branding = json.loads(fixture("silonet", "theme_branding.json"))
    branding["server_name"] = name
    return [
        FakeResponse(200, json.loads(fixture("silonet", "system_info.json"))),
        FakeResponse(200, {"server_id": server_id}),
        FakeResponse(200, branding),
    ]


def connectWindow(*steps):
    """PinLoginWindow double for modal() connect mode: runs each step in order."""
    window = pinWindow()
    window.isOpen = True
    window.modal = lambda: [step(window) for step in steps]
    return window


def click(control_id):
    return lambda window: window.onClick(control_id)


class SiloConnectTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.found = []
        for patch in (
            mock.patch.object(plexapp, "ACCOUNT", None),
            mock.patch.object(plexapp, "SERVERMANAGER", None),
            mock.patch.object(pnUtil, "ACCOUNT", None, create=True),
            mock.patch.object(pnUtil, "SERVERMANAGER", None, create=True),
            mock.patch.object(silo.discovery, "find", side_effect=lambda: self.found),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_discovered_lan_servers_connect_in_one_press(self):
        self.found = [
            Found("Living Room Silo", "http://192.168.1.20:8090", "srv-1"),
            Found("Office Silo", "http://192.168.1.30:8090", "srv-2"),
        ]
        seen = {}

        def pick_second(w):
            props = ENV.window_props[13001]
            seen["mode"] = props.get("mode")
            seen["discovered_has"] = props.get("discovered.has")
            seen["focused"] = getattr(w, "focused", None)
            seen["discovered"] = [(s.name, s.baseUrl) for s in w.discovered]
            w.selectedDiscoveredIndex = 1
            w.onClick(w.DISCOVERED_LIST_ID)

        window = connectWindow(pick_second)
        session = FakeSession(*probeAnswers(server_id="srv-2", name="Office Silo"))

        with mock.patch.object(signin.PinLoginWindow, "create", return_value=window):
            stored = silo.addServerDialog(DEVICE, session=session)

        self.assertEqual(seen["mode"], "connect")
        self.assertEqual(seen["discovered_has"], "1")
        self.assertEqual(seen["focused"], window.DISCOVERED_LIST_ID)
        self.assertEqual(
            seen["discovered"],
            [
                ("Living Room Silo", "http://192.168.1.20:8090"),
                ("Office Silo", "http://192.168.1.30:8090"),
            ],
        )
        self.assertEqual(
            (stored.baseUrl, stored.serverId), ("http://192.168.1.30:8090", "srv-2")
        )
        self.assertFalse([c for c in ENV.dialog_calls if c[0] == "input"])
        self.assertTrue(window.closed)

    def test_manual_address_entry_probes_inline_with_busy(self):
        ENV.dialog_answers = deque(["silo.lan:8090"])
        busy_seen = []
        orig_add = silo.addServer

        def track_busy(*args, **kwargs):
            busy_seen.append(ENV.window_props[13001].get("busy"))
            return orig_add(*args, **kwargs)

        window = connectWindow(
            click(signin.PinLoginWindow.ADDRESS_ID),
            click(signin.PinLoginWindow.CONNECT_ID),
        )
        session = FakeSession(*probeAnswers())

        with (
            mock.patch.object(signin.PinLoginWindow, "create", return_value=window),
            mock.patch.object(silo, "addServer", side_effect=track_busy),
        ):
            stored = silo.addServerDialog(DEVICE, session=session)

        self.assertEqual(busy_seen, ["1"])
        self.assertEqual(ENV.window_props[13001].get("busy"), "")
        self.assertEqual(
            (stored.baseUrl, stored.serverId), ("http://silo.lan:8090", "srv-1")
        )
        props = ENV.window_props[13001]
        self.assertEqual(props.get("label.connect.heading"), "Connect to Silo")
        self.assertEqual(props.get("label.address"), "Server address")
        self.assertEqual(props.get("label.address.hint"), "http://192.168.1.10:8090")
        self.assertTrue(window.closed)

    def test_inline_probe_errors_stay_on_card_without_optionsdialog(self):
        ENV.dialog_answers = deque(["down.lan:8090", "bad.lan:8090", "good.lan:8090"])
        errors_seen = []

        def record_error(w):
            errors_seen.append((w.closed, ENV.window_props[13001].get("error")))

        window = connectWindow(
            click(signin.PinLoginWindow.ADDRESS_ID),
            click(signin.PinLoginWindow.CONNECT_ID),
            record_error,
            click(signin.PinLoginWindow.ADDRESS_ID),
            click(signin.PinLoginWindow.CONNECT_ID),
            record_error,
            click(signin.PinLoginWindow.ADDRESS_ID),
            click(signin.PinLoginWindow.CONNECT_ID),
        )
        incompatible = FakeResponse(
            200, {"api_version": "0.1", "server_version": "0.0.1"}
        )
        session = FakeSession(
            requests.ConnectionError("refused"),
            incompatible,
            *probeAnswers(),
        )

        with (
            mock.patch.object(signin.PinLoginWindow, "create", return_value=window),
            mock.patch.object(optionsdialog, "show") as modal_err,
        ):
            stored = silo.addServerDialog(DEVICE, session=session)

        modal_err.assert_not_called()
        self.assertEqual(len(errors_seen), 2)
        self.assertFalse(errors_seen[0][0])
        self.assertIn(
            "Could not reach a Silo server at down.lan:8090", errors_seen[0][1]
        )
        self.assertFalse(errors_seen[1][0])
        self.assertIn(
            "bad.lan:8090 is not a Silo server SiloMod can use", errors_seen[1][1]
        )
        self.assertEqual(stored.baseUrl, "http://good.lan:8090")
        self.assertTrue(window.closed)

    def test_cancel_from_add_server_dialog_returns_none(self):
        window = connectWindow(click(signin.PinLoginWindow.CANCEL_ID))

        with mock.patch.object(signin.PinLoginWindow, "create", return_value=window):
            result = silo.addServerDialog(DEVICE, session=FakeSession())

        self.assertIsNone(result)
        props = ENV.window_props[13001]
        self.assertEqual(props.get("cancel.enabled"), "1")
        self.assertEqual(props.get("change.type"), "")
        self.assertEqual(silo.SERVERS.all(), [])
        self.assertTrue(window.closed)

    def test_back_to_media_center_selection_from_connect_raises_change_server_type(
        self,
    ):
        window = connectWindow(click(signin.PinLoginWindow.CHANGE_TYPE_ID))

        with (
            mock.patch.object(signin.PinLoginWindow, "create", return_value=window),
            self.assertRaises(providers.ChangeServerType),
        ):
            silo.addServerDialog(DEVICE, session=FakeSession(), changeType=True)

        self.assertEqual(ENV.window_props[13001].get("change.type"), "1")
        self.assertTrue(window.closed)

    def test_first_run_connect_transitions_in_place_to_sign_in_and_change_round_trips(
        self,
    ):
        """First-run connect -> sign-in -> Change -> connect (pre-filled) -> new server -> sign-in stays in ONE window."""
        ENV.dialog_answers = deque(["first.lan:8090", "second.lan:8090"])
        window = pinWindow()
        window.isOpen = True
        modes_seen = []
        connect_calls = []

        orig_setConnect = window.setConnect
        orig_setOptions = window.setOptions
        orig_setCode = window.setCode

        def on_connect(*args, **kwargs):
            orig_setConnect(*args, **kwargs)
            modes_seen.append(
                (
                    "connect",
                    ENV.window_props[13001].get("mode"),
                    window.closed,
                    window.address,
                )
            )
            connect_calls.append(kwargs.get("address", args[0] if args else ""))
            window.onClick(window.ADDRESS_ID)
            window.onClick(window.CONNECT_ID)

        def on_options(*args, **kwargs):
            orig_setOptions(*args, **kwargs)
            modes_seen.append(
                (
                    "signin",
                    ENV.window_props[13001].get("mode"),
                    window.closed,
                    window.address,
                )
            )

        sign_in_turns = [0]

        def on_code(code):
            orig_setCode(code)
            sign_in_turns[0] += 1
            if sign_in_turns[0] == 1:
                window.onClick(window.CHANGE_ID)

        window.setConnect = on_connect
        window.setOptions = on_options
        window.setCode = on_code

        profiles = FakeResponse(
            200,
            {
                "items": [
                    {"id": "p1", "name": "Jordan", "has_pin": False, "is_primary": True}
                ]
            },
        )
        session = FakeSession(
            *probeAnswers(server_id="srv-1", name="First"),
            *OPTIONS,
            started(),
            FakeResponse(200, {"status": "canceled"}),
            *probeAnswers(server_id="srv-2", name="Second"),
            *OPTIONS,
            started(),
            polled("approved", tokens=TOKENS),
            profiles,
        )

        with mock.patch.object(
            signin.PinLoginWindow, "create", return_value=window
        ) as create:
            self.assertTrue(silo.init(session=session))

        create.assert_called_once()  # ONE window across connect -> signin -> Change -> connect -> signin
        self.assertEqual(
            modes_seen,
            [
                ("connect", "connect", False, ""),
                ("signin", "signin", False, "http://first.lan:8090"),
                ("connect", "connect", False, "http://first.lan:8090"),
                ("signin", "signin", False, "http://second.lan:8090"),
            ],
        )
        self.assertEqual(connect_calls, ["", "http://first.lan:8090"])
        self.assertTrue(window.closed)

    def test_template_contains_connect_mode_controls_and_busy_overlay(self):
        engine = make_engine(self.mktemp())
        engine.apply("modern-2027", lambda *args: None, templates=["silo_signin"])
        with open(
            os.path.join(engine.target_dir, "script-plex-silo_signin.xml"),
            encoding="utf-8",
        ) as fp:
            root = ET.fromstring(fp.read())
        controls = {c.get("id"): c for c in root.iter("control") if c.get("id")}
        for cid in (
            signin.PinLoginWindow.ADDRESS_ID,
            signin.PinLoginWindow.CONNECT_ID,
            signin.PinLoginWindow.CANCEL_ID,
            signin.PinLoginWindow.DISCOVERED_LIST_ID,
            signin.PinLoginWindow.CHANGE_ID,
            signin.PinLoginWindow.CHANGE_TYPE_ID,
        ):
            self.assertIn(str(cid), controls)
        visibles = [v.text or "" for v in root.iter("visible")]
        self.assertTrue(any("Window.Property(mode),connect" in v for v in visibles))
        self.assertTrue(any("Window.Property(busy)" in v for v in visibles))

    def test_empty_address_shows_inline_error_and_stays_open(self):
        errors_seen = []
        window = connectWindow(
            click(signin.PinLoginWindow.CONNECT_ID),
            lambda w: errors_seen.append(
                (w.closed, ENV.window_props[13001].get("error"))
            ),
            click(signin.PinLoginWindow.CANCEL_ID),
        )

        with mock.patch.object(signin.PinLoginWindow, "create", return_value=window):
            self.assertIsNone(silo.addServerDialog(DEVICE, session=FakeSession()))

        self.assertEqual(
            errors_seen, [(False, "Enter the address of your Silo server.")]
        )
        self.assertTrue(window.closed)

    def test_change_cancel_returns_in_place_to_signin_without_closing(self):
        ENV.settings[silo.SERVERS_SETTING] = json.dumps(
            [{"base_url": "http://silo.lan:8090", "server_id": "srv-1", "name": "Silo"}]
        )
        window = pinWindow()
        window.isOpen = True
        transitions = []

        orig_setConnect = window.setConnect
        orig_setOptions = window.setOptions
        orig_setCode = window.setCode

        def on_connect(*args, **kwargs):
            orig_setConnect(*args, **kwargs)
            transitions.append(
                ("connect", ENV.window_props[13001].get("mode"), window.closed)
            )
            window.onClick(window.CANCEL_ID)

        def on_options(*args, **kwargs):
            orig_setOptions(*args, **kwargs)
            transitions.append(
                ("signin", ENV.window_props[13001].get("mode"), window.closed)
            )

        turns = [0]

        def on_code(code):
            orig_setCode(code)
            turns[0] += 1
            if turns[0] == 1:
                window.onClick(window.CHANGE_ID)

        window.setConnect = on_connect
        window.setOptions = on_options
        window.setCode = on_code

        profiles = FakeResponse(
            200,
            {
                "items": [
                    {"id": "p1", "name": "Jordan", "has_pin": False, "is_primary": True}
                ]
            },
        )
        session = FakeSession(
            *OPTIONS,
            started(),
            FakeResponse(200, {"status": "canceled"}),
            *OPTIONS,
            started(),
            polled("approved", tokens=TOKENS),
            profiles,
        )

        with mock.patch.object(
            signin.PinLoginWindow, "create", return_value=window
        ) as create:
            self.assertTrue(silo.init(session=session))

        create.assert_called_once()
        self.assertEqual(
            transitions,
            [
                ("signin", "signin", False),
                ("connect", "connect", False),
                ("signin", "signin", False),
            ],
        )
        self.assertTrue(window.closed)

    def test_back_in_connect_after_change_cancels_back_to_signin_not_abort(self):
        from kodi_six import xbmcgui

        window = pinWindow()
        window.closeOnConnect = False
        window.setConnect(
            address="http://silo.lan:8090", changeType=True, allowCancel=True
        )

        window.onAction(xbmcgui.ACTION_NAV_BACK)

        self.assertTrue(window.cancelled)
        self.assertFalse(window.abort)
        self.assertFalse(window.closed)

    def test_on_first_init_populates_discovered_control_list_and_focuses_it(self):
        items = []

        class FakeControlList:
            def reset(self):
                items.clear()

            def addItem(self, item):
                items.append(item)

            def getSelectedPosition(self):
                return 0

        window = pinWindow()
        window.getControl = lambda cid: (
            FakeControlList() if cid == window.DISCOVERED_LIST_ID else None
        )
        window.setConnect(
            discovered=[Found("Media Silo", "http://192.168.1.50:8090", "srv-5")]
        )

        window.onFirstInit()

        self.assertEqual(len(items), 1)
        self.assertEqual(
            (items[0].getLabel(), items[0].getLabel2()),
            ("Media Silo", "http://192.168.1.50:8090"),
        )
        self.assertEqual(window.focused, window.DISCOVERED_LIST_ID)

    def test_template_prevents_signin_controls_from_stealing_focus_in_connect_mode(self):
        engine = make_engine(self.mktemp())
        engine.apply("modern-2027", lambda *args: None, templates=["silo_signin"])
        with open(
            os.path.join(engine.target_dir, "script-plex-silo_signin.xml"),
            encoding="utf-8",
        ) as fp:
            root = ET.fromstring(fp.read())

        default_ctrl = root.find("defaultcontrol")
        self.assertIsNotNone(default_ctrl)
        self.assertNotEqual(
            (default_ctrl.text or "").strip(), str(signin.PinLoginWindow.USERNAME_ID)
        )
        self.assertNotEqual(default_ctrl.get("always"), "true")

        for vis in root.iter("visible"):
            self.assertNotEqual(
                vis.get("allowhiddenfocus"),
                "true",
                f"hidden view group must not allow hidden focus: {vis.text}",
            )

        controls = {c.get("id"): c for c in root.iter("control") if c.get("id")}
        for cid in (
            signin.PinLoginWindow.USERNAME_ID,
            signin.PinLoginWindow.PASSWORD_ID,
            signin.PinLoginWindow.SIGN_IN_ID,
        ):
            vis = controls[str(cid)].find("visible")
            self.assertIsNotNone(vis, f"sign-in control {cid} needs its own <visible>")
            self.assertIn("!String.IsEqual(Window.Property(mode),connect)", vis.text or "")
            self.assertIn("Window.Property(password.enabled)", vis.text or "")

        for cid in (
            signin.PinLoginWindow.ADDRESS_ID,
            signin.PinLoginWindow.CONNECT_ID,
            signin.PinLoginWindow.CANCEL_ID,
            signin.PinLoginWindow.DISCOVERED_LIST_ID,
        ):
            vis = controls[str(cid)].find("visible")
            self.assertIsNotNone(vis, f"connect control {cid} needs its own <visible>")
            self.assertIn("String.IsEqual(Window.Property(mode),connect)", vis.text or "")
            self.assertNotIn("!String.IsEqual(Window.Property(mode),connect)", vis.text or "")

    def test_connect_mode_ignores_signin_control_clicks_and_clears_password_enabled(self):
        from silonet.server_info import LoginOptions

        window = pinWindow()
        window.setOptions(LoginOptions("Silo", "", True), "http://silo.lan:8090", "jordan")
        self.assertEqual(ENV.window_props[13001].get("password.enabled"), "1")

        window.setConnect(address="")
        self.assertEqual(ENV.window_props[13001].get("password.enabled"), "")

        ENV.dialog_answers = deque(["should-not-be-read"])
        window.onClick(window.USERNAME_ID)
        window.onClick(window.PASSWORD_ID)
        window.onClick(window.SIGN_IN_ID)
        window.onClick(window.CHANGE_ID)

        self.assertEqual([c for c in ENV.dialog_calls if c[0] == "input"], [])
        self.assertFalse(window.submitted)
        self.assertFalse(window.change)

    def test_signin_mode_ignores_connect_control_clicks(self):
        from silonet.server_info import LoginOptions

        window = pinWindow()
        window.connector = mock.Mock()
        window.setOptions(LoginOptions("Silo", "", True), "http://silo.lan:8090", "jordan")

        ENV.dialog_answers = deque(["should-not-be-read"])
        window.onClick(window.ADDRESS_ID)
        window.onClick(window.CONNECT_ID)
        window.onClick(window.CANCEL_ID)
        window.onClick(window.DISCOVERED_LIST_ID)

        self.assertEqual([c for c in ENV.dialog_calls if c[0] == "input"], [])
        window.connector.assert_not_called()
        self.assertFalse(window.cancelled)

    def test_reopening_server_address_after_typing_keeps_focus_on_address(self):
        window = pinWindow()
        window.setConnect(address="")
        ENV.dialog_answers = deque(["192.168.1.50", "", "192.168.1.60"])

        window.focused = None
        window.onClick(window.ADDRESS_ID)
        self.assertEqual(window.address, "192.168.1.50")
        self.assertEqual(window.focused, window.ADDRESS_ID)

        # Closing/canceling the text dialog also keeps focus on ADDRESS_ID.
        window.focused = None
        window.onClick(window.ADDRESS_ID)
        self.assertEqual(window.address, "192.168.1.50")
        self.assertEqual(window.focused, window.ADDRESS_ID)

        # Opening it again asks for Server address, never Username.
        window.onClick(window.ADDRESS_ID)
        self.assertEqual(window.address, "192.168.1.60")
        input_headings = [c[1][0] for c in ENV.dialog_calls if c[0] == "input"]
        self.assertEqual(input_headings, ["Server address", "Server address", "Server address"])

    def test_on_reinit_restores_active_mode_focus(self):
        window = pinWindow()
        window.setConnect(address="")
        window.focused = window.USERNAME_ID

        window.onReInit()

        self.assertEqual(window.focused, window.ADDRESS_ID)
