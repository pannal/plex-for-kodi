<!-- ========== SIDEBAR RAIL ========== -->
<!-- Persistent vertical nav rail: icons-only when unfocused, icons+labels while any
     descendant (section list, server/user buttons) has focus.
     Declared last so it z-orders above everything else, including hub content and the
     overlays above - Kodi gives controls no independent z-index, only paint order, and
     there's no way to make that conditional on the rail's expand state. Posters clip
     before reaching the collapsed rail's full width instead (see the hub grouplist's own
     posx comment in script-plex-home.xml.tpl), so they read as sliding behind the rail
     rather than getting cut off mid-icon. -->
<control type="group" id="9000">
    <posx>0</posx>
    <posy>0</posy>
    <width>300</width>
    <height>1080</height>
    <defaultcontrol>{{ sidebar_list_id|default(9001) }}</defaultcontrol>

    <!-- User button at top (overlays avatar area) -->
    <!-- The user and server buttons: 9002/9003 (windowutils.SIDEBAR_*), clear of the 201/202 most screens use for
         Home and Search; Home passes its own 202/201 (sidebar_user_id/sidebar_server_id). -->
    {% include "includes/sidebar_focus_pill.xml.tpl" with control_id=sidebar_user_id|default(9002) & y=vscale(42) & height=vscale(64) & bar_y=vscale(54) & bar_h=vscale(40) & fill="$INFO[Window(10000).Property(script.plex.menu.trigger)]" & border="$INFO[Window(10000).Property(script.plex.menu.trigger_border)]" %}
    <control type="button" id="{{ sidebar_user_id|default(9002) }}">
        <posx>8</posx>
        <!-- posy=42, not 30: measured against official Plex, the avatar's center sits at y=74, not the
             62 this (and the avatar group below, which this button overlays) computed to. -->
        <posy>{{ vscale(42) }}</posy>
        <width>284</width>
        <height>{{ vscale(64) }}</height>
        <font>font10</font>
        <textcolor>00000000</textcolor>
        <focusedcolor>00000000</focusedcolor>
        <align>left</align>
        <aligny>center</aligny>
        <onup>{{ sidebar_server_id|default(9003) }}</onup>
        {% if sidebar_search_id %}<ondown>{{ sidebar_search_id }}</ondown>{% else %}<ondown condition="Control.IsVisible(9600)">9500</ondown><ondown>{{ sidebar_server_id|default(9003) }}</ondown>{% endif %}
        {% include "includes/sidebar_right.xml.tpl" %}
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <label> </label>
    </control>
    <!-- User avatar area at top (visual overlay, not focusable) -->
    <control type="group">
        <posx>0</posx>
        <!-- posy=42, not 30: see the user button's own comment above - moves the 44-tall avatar image (itself
             at posy=10 within this group) down 12px so its center lands at y=74, matching official
             Plex's own measured avatar position (was y=62). -->
        <posy>{{ vscale(42) }}</posy>
        <width>300</width>
        <height>{{ vscale(80) }}</height>
        <!-- Avatar image (always visible) -->
        <control type="image">
            <posx>18</posx>
            <posy>{{ vscale(10) }}</posy>
            <width>44</width>
            <height>{{ vscale(44) }}</height>
            <texture diffuse="script.plex/home/avatar-diffuse.png" fallback="script.plex/gray-square.png">$INFO[Window.Property(user.avatar)]</texture>
        </control>
        <!-- Avatar letter fallback (always visible when no avatar) -->
        <control type="label">
            <visible>String.IsEmpty(Window.Property(user.avatar))</visible>
            <posx>18</posx>
            <posy>{{ vscale(10) }}</posy>
            <width>44</width>
            <height>{{ vscale(44) }}</height>
            <font>font12</font>
            <align>center</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <label>[B]$INFO[Window.Property(user.avatar.letter)][/B]</label>
        </control>
        <control type="image">
            <visible>!String.IsEmpty(Window(10000).Property(script.plex.update_available))</visible>
            <posx>50</posx>
            <posy>{{ vscale(40) }}</posy>
            <width>16</width>
            <height>{{ vscale(14) }}</height>
            <texture>script.plex/home/device/update_small.png</texture>
            <colordiffuse>FF00CC00</colordiffuse>
        </control>
        <!-- Username label (expanded only) -->
        <control type="label">
            <visible>ControlGroup(9000).HasFocus(0)</visible>
            <animation effect="fade" start="0" end="100" time="200">Visible</animation>
            <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
            <posx>75</posx>
            <posy>{{ vscale(10) }}</posy>
            <width>210</width>
            <height>{{ vscale(44) }}</height>
            <font>font12</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <label>$INFO[Window.Property(user.name)]</label>
        </control>
    </control>

    <!-- Section list (sidebar items) -->
    <!-- The rows' focus conditions (sidebar_open, sidebar_list): Kodi's own, ControlGroup(9000)/Control.HasFocus(9001),
         or - while a dialog that opens over the sidebar is up - script.plex.sidebar_focus ("list" while this list
         had focus, "other" while the user or Libraries button had; SidebarMixin.trackSidebarFocus()). Kodi gives a
         list row's controls no window (GUIListItemLayout creates them with parent 0), so its own conditions read
         the dialog on top: under a picker the rows dropped to icons while the sidebar stayed expanded. With no
         dialog they read the screen, at once - the property, set by focus events that come a few frames late,
         alone showed the labels over a new screen's content as it opened (2026-10-23). Not the busy spinner: it
         shows while a screen opens, just when the property is stale. So the dialogs named, every one that opens
         from the sidebar or over one that did: the pickers, the sidebar's menu, Settings and Kodi's number pad
         and yes/no box it opens, the card list, the confirm box, the user menu, the file browser. Not Map key to
         home's key capture (settings.SchnorchelDialog): it's DialogNotification.xml, the toasts' window too. -->
    {% with sidebar_open = "[ControlGroup(9000).HasFocus(0) | [!String.IsEmpty(Window(10000).Property(script.plex.sidebar_focus)) + [Window.IsVisible(script-plex-card_list.xml) | Window.IsVisible(script-plex-options_dialog.xml) | Window.IsVisible(script-plex-user_menu.xml) | Window.IsVisible(script-plex-sidebar_menu.xml) | Window.IsVisible(script-plex-settings_picker.xml) | Window.IsVisible(filebrowser) | Window.IsVisible(numericinput) | Window.IsVisible(yesnodialog)]]]" %}
    {% if sidebar_search_id %}
    <!-- Search as a button of its own above the list (Home's 203), drawn like the list's rows: Home's section list
         holds its sections alone. -->
    {% include "includes/sidebar_focus_pill.xml.tpl" with control_id=sidebar_search_id & y=vscale(132) & height=vscale(60) & bar_y=vscale(144) & bar_h=vscale(36) & fill="$INFO[Window(10000).Property(script.plex.menu.trigger)]" & border="$INFO[Window(10000).Property(script.plex.menu.trigger_border)]" %}
    <control type="button" id="{{ sidebar_search_id }}">
        <posx>8</posx>
        <posy>{{ vscale(132) }}</posy>
        <width>284</width>
        <height>{{ vscale(60) }}</height>
        <font>font10</font>
        <textcolor>00000000</textcolor>
        <focusedcolor>00000000</focusedcolor>
        <onup>{{ sidebar_user_id|default(9002) }}</onup>
        <ondown condition="Control.IsVisible(9600)">9500</ondown>
        <ondown>{{ sidebar_server_id|default(9003) }}</ondown>
        {% include "includes/sidebar_right.xml.tpl" %}
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <label> </label>
    </control>
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(118) }}</posy>
        <width>300</width>
        <height>{{ vscale(88) }}</height>
        <control type="image">
            <visible>!Control.HasFocus({{ sidebar_search_id }})</visible>
            <posx>26</posx>
            <posy>{{ vscale(30) }}</posy>
            <width>28</width>
            <height>{{ vscale(28) }}</height>
            <texture>script.plex/buttons/search.png</texture>
            <colordiffuse>99FFFFFF</colordiffuse>
        </control>
        <control type="image">
            <visible>Control.HasFocus({{ sidebar_search_id }})</visible>
            <posx>26</posx>
            <posy>{{ vscale(30) }}</posy>
            <width>28</width>
            <height>{{ vscale(28) }}</height>
            <texture>script.plex/buttons/search.png</texture>
            <colordiffuse>FFE5A00D</colordiffuse>
        </control>
        <control type="label">
            <visible>{{ sidebar_open }}</visible>
            <posx>68</posx>
            <posy>0</posy>
            <width>220</width>
            <height>{{ vscale(88) }}</height>
            <font>font10</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>99FFFFFF</textcolor>
            <label>$ADDON[{{ core.addon_id }} 32431]</label>
        </control>
    </control>
    {% endif %}
    <!-- A vertical grouplist of button rows, not a list/fixedlist container: Kodi's CGUIBaseContainer::OnAction
         switches to a fractional hold-scroll accumulator after 100ms (HOLD_TIME_START) and unconditionally returns
         true even on frames where 0 items move or at the ends of the list, causing PlayActionSound to fire multiple
         clicks per visual move at an erratic rate and stalling navigation at the top/bottom. Button rows step 1:1
         with key repeats and wrap cleanly through the User/Search and Server buttons. -->
    {% with bottom_target = sidebar_server_id|default(9003) %}
    <control type="grouplist" id="{{ sidebar_list_id|default(9001) }}">
        <posx>0</posx>
        <posy>{% if sidebar_search_id %}{{ vscale(206) }}{% else %}{{ vscale(118) }}{% endif %}</posy>
        <width>300</width>
        <!-- with the Search row a button of its own (sidebar_search_id), the list starts a row lower and fills down to the bottom-anchored server button (792px = 9 rows on Home, 880px = 10 rows on sub-screens at 16:9) -->
        <height>{% if sidebar_search_id %}{{ sub(1080, vscale(288)) }}{% else %}{{ sub(1080, vscale(200)) }}{% endif %}</height>
        {% include "includes/sidebar_right.xml.tpl" %}
        <onup>{% if sidebar_search_id %}{{ sidebar_search_id }}{% else %}{{ sidebar_user_id|default(9002) }}{% endif %}</onup>
        <ondown>{{ bottom_target }}</ondown>
        <scrolltime>200</scrolltime>
        <orientation>vertical</orientation>
        <itemgap>0</itemgap>
        {% for i in range(core.sidebar_sub_rows) %}
        {% if not sidebar_search_id or i < core.sidebar_home_rows %}
        {% with btn_id = 9500 + i & grp_id = 9600 + i & pfx = "sidebar.row." %}
        <control type="group" id="{{ grp_id }}">
            <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.item))</visible>
            <width>300</width>
            <height>{{ vscale(88) }}</height>
            <defaultcontrol>{{ btn_id }}</defaultcontrol>
            {% include "includes/sidebar_focus_pill.xml.tpl" with control_id=btn_id & use_row_focus=True & row_index=i & y=vscale(14) & height=vscale(60) & bar_y=vscale(26) & bar_h=vscale(36) & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            <control type="button" id="{{ btn_id }}">
                <posx>8</posx>
                <posy>{{ vscale(14) }}</posy>
                <width>284</width>
                <height>{{ vscale(60) }}</height>
                <font>font10</font>
                <textcolor>00000000</textcolor>
                <focusedcolor>00000000</focusedcolor>
                {% if i == 0 %}<onup condition="!String.IsEmpty(Window.Property(sidebar.can_scroll_up))">noop</onup>{% endif %}
                <onup>{% if i == 0 %}{% if sidebar_search_id %}{{ sidebar_search_id }}{% else %}{{ sidebar_user_id|default(9002) }}{% endif %}{% else %}{{ btn_id - 1 }}{% endif %}</onup>
                {% if i + 1 < core.sidebar_home_rows %}<ondown condition="Control.IsVisible({{ grp_id + 1 }})">{{ btn_id + 1 }}</ondown>{% elif sidebar_search_id %}<ondown condition="!String.IsEmpty(Window.Property(sidebar.can_scroll_down))">noop</ondown>{% elif i + 1 < core.sidebar_sub_rows %}<ondown condition="Control.IsVisible({{ grp_id + 1 }})">{{ btn_id + 1 }}</ondown>{% else %}<ondown condition="!String.IsEmpty(Window.Property(sidebar.can_scroll_down))">noop</ondown>{% endif %}
                <ondown>{{ bottom_target }}</ondown>
                <onleft>noop</onleft>
                {% include "includes/sidebar_right.xml.tpl" %}
                <texturefocus>-</texturefocus>
                <texturenofocus>-</texturenofocus>
                <label> </label>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.active))</visible>
                <posx>0</posx>
                <posy>{{ vscale(24) }}</posy>
                <width>3</width>
                <height>{{ vscale(40) }}</height>
                <texture>script.plex/white-square.png</texture>
                <colordiffuse>FFE5A00D</colordiffuse>
            </control>
            <control type="image">
                <visible>Control.HasFocus({{ btn_id }}) | !String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.active))</visible>
                <posx>26</posx>
                <posy>{{ vscale(30) }}</posy>
                <width>28</width>
                <height>{{ vscale(28) }}</height>
                <texture>$INFO[Window.Property({{ pfx }}{{ i }}.icon)]</texture>
                <colordiffuse>FFE5A00D</colordiffuse>
            </control>
            <control type="image">
                <visible>!Control.HasFocus({{ btn_id }}) + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.active))</visible>
                <animation effect="fade" start="100" end="15" time="0" condition="!{{ sidebar_open }} | !String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                <animation effect="fade" start="100" end="60" time="0" condition="{{ sidebar_open }} + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                <posx>26</posx>
                <posy>{{ vscale(30) }}</posy>
                <width>28</width>
                <height>{{ vscale(28) }}</height>
                <texture>$INFO[Window.Property({{ pfx }}{{ i }}.icon)]</texture>
                <colordiffuse>FFFFFFFF</colordiffuse>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.mapped)) + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.mapped.broken))</visible>
                <animation effect="fade" start="100" end="60" time="0" condition="!Control.HasFocus({{ btn_id }})">Conditional</animation>
                <posx>46</posx>
                <posy>{{ vscale(26) }}</posy>
                <width>8</width>
                <height>{{ vscale(8) }}</height>
                <texture>script.plex/white-square-rounded-4r.png</texture>
                <colordiffuse>AAFFFFFF</colordiffuse>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.mapped.broken))</visible>
                <animation effect="fade" start="100" end="80" time="0" condition="!Control.HasFocus({{ btn_id }})">Conditional</animation>
                <posx>46</posx>
                <posy>{{ vscale(26) }}</posy>
                <width>8</width>
                <height>{{ vscale(8) }}</height>
                <texture>script.plex/white-square-rounded-4r.png</texture>
                <colordiffuse>FFFF4444</colordiffuse>
            </control>
            <control type="group">
                <visible>{{ sidebar_open }}</visible>
                <control type="label">
                    <visible>String.IsEmpty(Window.Property({{ pfx }}{{ i }}.server.name))</visible>
                    <animation effect="fade" start="100" end="60" time="0" condition="!Control.HasFocus({{ btn_id }}) + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <animation effect="fade" start="100" end="25" time="0" condition="!Control.HasFocus({{ btn_id }}) + !String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <posx>68</posx>
                    <posy>0</posy>
                    <width>220</width>
                    <height>{{ vscale(88) }}</height>
                    <font>font10</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[Window.Property({{ pfx }}{{ i }}.label)]</label>
                </control>
                <control type="label">
                    <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.server.name))</visible>
                    <animation effect="fade" start="100" end="60" time="0" condition="!Control.HasFocus({{ btn_id }}) + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <animation effect="fade" start="100" end="25" time="0" condition="!Control.HasFocus({{ btn_id }}) + !String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <posx>68</posx>
                    <posy>{{ vscale(19) }}</posy>
                    <width>220</width>
                    <height>{{ vscale(28) }}</height>
                    <font>font10</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[Window.Property({{ pfx }}{{ i }}.label)]</label>
                </control>
                <control type="label">
                    <visible>!String.IsEmpty(Window.Property({{ pfx }}{{ i }}.server.name))</visible>
                    <animation effect="fade" start="100" end="67" time="0" condition="!Control.HasFocus({{ btn_id }}) + String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <animation effect="fade" start="100" end="33" time="0" condition="!Control.HasFocus({{ btn_id }}) + !String.IsEmpty(Window.Property({{ pfx }}{{ i }}.is.offline))">Conditional</animation>
                    <posx>68</posx>
                    <posy>{{ vscale(48) }}</posy>
                    <width>220</width>
                    <height>{{ vscale(20) }}</height>
                    <font>font8</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>99FFFFFF</textcolor>
                    <label>$INFO[Window.Property({{ pfx }}{{ i }}.server.name)]</label>
                </control>
            </control>
        </control>
        {% endwith %}
        {% endif %}
        {% endfor %}
    </control>
    {% endwith %}

    <!-- Server button at bottom of sidebar -->
    {% endwith %}
    {% include "includes/sidebar_focus_pill.xml.tpl" with control_id=sidebar_server_id|default(9003) & bottom=vscale(21) & height=vscale(50) & bar_bottom=vscale(31) & bar_h=vscale(30) & fill="$INFO[Window(10000).Property(script.plex.menu.trigger)]" & border="$INFO[Window(10000).Property(script.plex.menu.trigger_border)]" %}
    <control type="button" id="{{ sidebar_server_id|default(9003) }}">
        <posx>8</posx>
        <!-- bottom=21 (1080 - 21 - 50 = 1009 at 16:9): keeps the server button anchored to the bottom
             edge on narrower aspect ratios (16:10, 4:3) instead of floating mid-screen. -->
        <bottom>{{ vscale(21) }}</bottom>
        <width>284</width>
        <height>{{ vscale(50) }}</height>
        <font>font10</font>
        <textcolor>00000000</textcolor>
        <focusedcolor>00000000</focusedcolor>
        <disabledcolor>00000000</disabledcolor>
        <align>center</align>
        <aligny>center</aligny>
        {% if sidebar_search_id %}{% with last_row = sub(core.sidebar_home_rows, 1) %}{% for i in range(core.sidebar_home_rows) %}{% with rev = sub(last_row, i) %}<onup condition="Control.IsVisible({{ add(9600, rev) }})">{{ add(9500, rev) }}</onup>{% endwith %}{% endfor %}{% endwith %}{% else %}{% with last_row = sub(core.sidebar_sub_rows, 1) %}{% for i in range(core.sidebar_sub_rows) %}{% with rev = sub(last_row, i) %}<onup condition="Control.IsVisible({{ add(9600, rev) }})">{{ add(9500, rev) }}</onup>{% endwith %}{% endfor %}{% endwith %}{% endif %}
        <onup>{% if sidebar_search_id %}{{ sidebar_search_id }}{% else %}{{ sidebar_user_id|default(9002) }}{% endif %}</onup>
        {% include "includes/sidebar_right.xml.tpl" %}
        <ondown>{{ sidebar_user_id|default(9002) }}</ondown>
        <texturefocus>-</texturefocus>
        <texturenofocus>-</texturenofocus>
        <label> </label>
    </control>
    <!-- Server icon + name overlay -->
    <control type="group">
        <posx>10</posx>
        <bottom>{{ vscale(21) }}</bottom>
        <width>280</width>
        <height>{{ vscale(50) }}</height>
        <control type="image">
            <posx>15</posx>
            <posy>{{ vscale(10) }}</posy>
            <width>30</width>
            <height>{{ vscale(30) }}</height>
            <texture>$INFO[Window.Property(server.icon)]</texture>
        </control>
        <!-- Server name (expanded only) -->
        <control type="label">
            <visible>ControlGroup(9000).HasFocus(0)</visible>
            <animation effect="fade" start="0" end="100" time="200">Visible</animation>
            <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
            <posx>55</posx>
            <posy>0</posy>
            <width>210</width>
            <height>{{ vscale(50) }}</height>
            <font>font10</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <label>$INFO[Window.Property(server.name)]</label>
        </control>
    </control>
</control>
