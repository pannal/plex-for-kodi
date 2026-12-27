<!-- Slim translucent Modern (2027) floating menu frame (mockups-1002):
     Zero full-screen dim; GPU-tinted static white 9-slice panel, border, focused row pill,
     visibility-gated On/Off toggle slider, radio circle, submenu chevron, and hairline divider.
     Shared by SelectDialog, WideSelectDialog, SidebarMenuDialog, UserMenuDialog,
     SettingsPickerDialog, and VideoSettingsDialog. -->
<control type="group" id="200">
    {% if osd_settings %}
    <visible>!String.IsEmpty(Window.Property(initialized)) + String.IsEmpty(Window.Property(submenu.hidden)) + !Window.IsVisible(sliderdialog) + !Window.IsVisible(osdvideosettings) + !Window.IsVisible(osdaudiosettings) + !Window.IsVisible(osdsubtitlesettings) + !Window.IsVisible(subtitlesearch) + !Window.IsActive(selectdialog) + !Window.IsVisible(osdcmssettings)</visible>
    {% else %}
    <!-- out of the way of what its choices open: Kodi's subtitle search and the delay slider -->
    <visible>!String.IsEmpty(Window.Property(initialized)) + String.IsEmpty(Window.Property(submenu.hidden)) + !Window.IsVisible(subtitlesearch) + !Window.IsVisible(sliderdialog)</visible>
    <!-- A sidebar section's menu (SelectDialog's beside_sidebar): panel left edge at 325, list at 337,
         positioned on frame 0 so slower devices never flash at the right edge first. -->
    <animation effect="slide" end="{{ 337 - frame_x }},0" time="0" condition="!String.IsEmpty(Window.Property(beside_sidebar))">Conditional</animation>
    {% endif %}
    {% if core.panel_crossfade %}
    <animation effect="fade" start="0" end="100" time="90">Visible</animation>
    {% endif %}
    <posx>{{ frame_x }}</posx>
    <posy>{{ frame_y|vscale }}</posy>
    <control type="image" id="202">
        <posx>-52</posx>
        <posy>{{ shadow_y|vscale }}</posy>
        <width>{{ shadow_width }}</width>
        <height>{{ shadow_height|vscale }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id=201 & border_id=203 & x=-12 & y=backdrop_y|vscale & width=backdrop_width & height=backdrop_height|vscale %}
    <control type="label" id="204">
        <visible>!String.IsEmpty(Window.Property(heading))</visible>
        <posx>16</posx>
        <posy>{{ vscale(-42) }}</posy>
        <width>{{ list_width - 32 }}</width>
        <height>{{ vscale(36) }}</height>
        <font>font20_title</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>B8FFFFFF</textcolor>
        <scroll>true</scroll>
        <scrollspeed>45</scrollspeed>
        <label>$INFO[Window.Property(heading)]</label>
    </control>
    <control type="list" id="100">
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ list_width }}</width>
        <height>{{ list_height|vscale }}</height>
        <onup>noop</onup>
        <ondown>noop</ondown>
        <onleft>noop</onleft>
{% if settings_tree %}
        <onright>noop</onright>
{% else %}
        <!-- Right on a 'more' row stays for its submenu (dialog.handleFloatingMenuAction); elsewhere the scrollbar -->
        <onright condition="!String.IsEmpty(Container(100).ListItem.Property(more))">noop</onright>
        <onright condition="String.IsEmpty(Container(100).ListItem.Property(more))">101</onright>
{% endif %}
        <scrolltime>160</scrolltime>
        <orientation>vertical</orientation>
        <pagecontrol>101</pagecontrol>
        {# the row as it rests, then focused: brighter, scrolling text on the focus pill #}
        {% for focused, layout, text, detail, scroll, tick, chevron, accent, status_tint, local_tint in ((False, 'itemlayout', 'E6FFFFFF', '99FFFFFF', 0, '$INFO[Window(10000).Property(script.plex.menu.accent)]', '$INFO[Window(10000).Property(script.plex.menu.chevron)]', '$INFO[Window(10000).Property(script.plex.menu.accent)]', 'CCFFFFFF', '99FFFFFF'), (True, 'focusedlayout', 'FFFFFFFF', 'FFFFFFFF', 45, 'FFFFFFFF', 'FFFFFFFF', '$INFO[Window(10000).Property(script.plex.menu.accent_focus)]', 'FFFFFFFF', 'FFFFFFFF')) %}
        <{{ layout }} height="{{ row_height|vscale }}">
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(divider))" & x=12 & y=0 & width=list_width - 24 %}
            <control type="group">
                <visible>String.IsEmpty(ListItem.Property(group))</visible>
                {% if settings_tree %}
                <animation effect="fade" end="45" time="0" condition="!String.IsEmpty(ListItem.Property(disabled))">Conditional</animation>
                {% endif %}
                <animation effect="fade" end="55" time="0" condition="!String.IsEmpty(ListItem.Property(server.unreachable))">Conditional</animation>
                {% if focused %}
                <!-- Single focused row pill + hairline border -->
                {% include "includes/menu_pill.xml.tpl" with visible="Control.HasFocus(100)" & x=0 & y=vscale(3) & width=list_width & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
                {% endif %}
                {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Label2) + String.IsEmpty(ListItem.Property(menu))" & x=16 & y=0 & width=text_width & height=row_height|vscale & font="font8" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Label2) + !String.IsEmpty(ListItem.Property(menu))" & x=16 & y=0 & width=text_width & height=row_height|vscale & font="font20_title" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Label2) + String.IsEmpty(ListItem.Property(menu))" & x=16 & y=line1_y|vscale & width=text_width & height=vscale(24) & font="font8" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Label2) + !String.IsEmpty(ListItem.Property(menu))" & x=16 & y=line1_y|vscale & width=text_width & height=vscale(24) & font="font20_title" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Label2)" & x=16 & y=line2_y|vscale & width=text_width & height=vscale(22) & font="font8" & align="left" & color=detail & scroll=scroll & info="ListItem.Label2" %}
                <!-- On/Off toggle slider (visibility-gated, GPU-only) -->
                {% include "includes/menu_toggle.xml.tpl" with x=list_width - 52 & y=22 & focused=focused & prefix="" %}
                <!-- Radio circle -->
                {% include "includes/menu_radio.xml.tpl" with x=list_width - 34 & y=23 & focused=focused & check_current=True %}
                <!-- Legacy tick (e.g. Watch Together readiness, active server) when row is neither toggle nor radio nor submenu -->
                {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(more)) + [!String.IsEmpty(ListItem.Property(current)) | !String.IsEmpty(ListItem.Property(selected))]" & x=list_width - 36 & y=21 & size=22 & texture="script.plex/indicators/tick.png" & diffuse="" & tint=tick %}
                <!-- Server status (secure / unreachable / refreshing) and local LAN icons for Plex server menu -->
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(server.status)) + String.IsEmpty(ListItem.Property(current)) + String.IsEmpty(ListItem.Property(selected))" & x=list_width - 36 & y=22 & size=20 & texture="script.plex/home/device/$INFO[ListItem.Property(server.status)]" & diffuse="" & tint=status_tint %}
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(server.status)) + [!String.IsEmpty(ListItem.Property(current)) | !String.IsEmpty(ListItem.Property(selected))]" & x=list_width - 66 & y=22 & size=20 & texture="script.plex/home/device/$INFO[ListItem.Property(server.status)]" & diffuse="" & tint=status_tint %}
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(server.local)) + String.IsEmpty(ListItem.Property(server.status)) + String.IsEmpty(ListItem.Property(current)) + String.IsEmpty(ListItem.Property(selected))" & x=list_width - 36 & y=23 & size=20 & texture="script.plex/home/device/home.png" & diffuse="" & tint=local_tint %}
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(server.local)) + [[!String.IsEmpty(ListItem.Property(server.status)) + String.IsEmpty(ListItem.Property(current)) + String.IsEmpty(ListItem.Property(selected))] | [String.IsEmpty(ListItem.Property(server.status)) + [!String.IsEmpty(ListItem.Property(current)) | !String.IsEmpty(ListItem.Property(selected))]]]" & x=list_width - 66 & y=23 & size=20 & texture="script.plex/home/device/home.png" & diffuse="" & tint=local_tint %}
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(server.local)) + !String.IsEmpty(ListItem.Property(server.status)) + [!String.IsEmpty(ListItem.Property(current)) | !String.IsEmpty(ListItem.Property(selected))]" & x=list_width - 96 & y=23 & size=20 & texture="script.plex/home/device/home.png" & diffuse="" & tint=local_tint %}
                <!-- Active dot beside submenu chevron (e.g. active edition row in Versions) -->
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(more)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + [!String.IsEmpty(ListItem.Property(current)) | !String.IsEmpty(ListItem.Property(selected))]" & x=list_width - 54 & y=23 & size=18 & texture="script.plex/menu/radio-dot.png" & diffuse="" & tint=accent %}
                <!-- Submenu chevron -->
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(more)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio))" & x=list_width - 34 & y=23 & size=18 & texture="script.plex/indicators/angle-small-right.png" & diffuse="" & tint=chevron %}
            </control>
            <!-- Section heading row (dialog.optionGroup()) -->
            {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(group))" & x=16 & y=vscale(24) & width=list_width - 32 & height=vscale(30) & font="font20_title" & align="left" & color="A8FFFFFF" & scroll=0 & info="ListItem.Label" %}
        </{{ layout }}>
        {% endfor %}
    </control>
    {% include "includes/menu_scrollbar.xml.tpl" with bar_id=101 & visible="" & x=list_width & area=36 & inset=2 & height=list_height|vscale & list_id=100 %}
</control>
