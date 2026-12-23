{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block headers %}<!-- over the option pickers (101), which a choice can leave open beneath this, and the video player's
     OSD (100) -->
<zorder>102</zorder><defaultcontrol>1001</defaultcontrol>{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block controls %}
<!-- Confirm, alert, and changelog dialog (optionsdialog.py) in the Modern (2027) menu palette:
     zero full-screen dim, GPU-tinted menu_panel (menu.surface + menu.border) with drop shadow,
     font25_title heading centred in the top 66, font10 message 25 in, and a centred row of
     palette-tinted answer pills (menu.focus/menu.focus_border focused, menu.chip/menu.border unfocused).
     OptionsDialog.fitFrame() sizes the message, panel, border, and shadow and centres group 200
     before setting initialized. -->
<control type="group" id="200">
    <visible>!String.IsEmpty(Window.Property(initialized))</visible>
    {% if core.panel_crossfade %}
    <animation effect="fade" start="0" end="100" time="90">Visible</animation>
    {% endif %}
    <posx>640</posx>
    <posy>{{ vscale(445) }}</posy>
    <control type="image" id="202">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>720</width>
        <height>{{ vscale(269) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id=201 & border_id=204 & x=0 & y=0 & width=640 & height=vscale(189) %}
    {% include "includes/dlg_title.xml.tpl" with prop="header" %}
    <!-- auto-scrolls only if a message ever outgrows its box (fitFrame() caps it at 12 lines) -->
    <control type="textbox" id="300">
        <posx>25</posx>
        <posy>{{ vscale(66) }}</posy>
        <width>590</width>
        <height>{{ vscale(32) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFDDDDDD</textcolor>
        <scrolltime>200</scrolltime>
        <autoscroll delay="3000" time="3000" repeat="3000"></autoscroll>
        <label>$INFO[Window.Property(info)]</label>
    </control>
    <!-- Answer buttons in a plain group (203) that fitFrame() moves: Kodi's Python can't fetch a
         grouplist. Buttons carry GPU-tinted menu.focus / menu.chip fills; the matching non-focusable
         border overlay grouplist directly below draws the menu.focus_border / menu.border hairlines
         at the exact auto-computed button widths. -->
    <control type="group" id="203">
    <posx>20</posx>
    <posy>{{ vscale(114) }}</posy>
    <control type="grouplist" id="100">
        <defaultcontrol always="true">1001</defaultcontrol>
        <posx>0</posx>
        <posy>0</posy>
        <width>600</width>
        <height>{{ vscale(55) }}</height>
        <align>center</align>
        <itemgap>6</itemgap>
        <orientation>horizontal</orientation>
        <scrolltime>0</scrolltime>
        <onleft>noop</onleft>
        <onright>noop</onright>
        <onup>noop</onup>
        <ondown>noop</ondown>
        {% for n, cid in ((0, 1001), (1, 1002), (2, 1003)) %}
        <control type="button" id="{{ cid }}">
            <visible{% if n == 0 %} allowhiddenfocus="true"{% endif %}>!String.IsEmpty(Window.Property(button.{{ n }}))</visible>
            <enable>String.IsEmpty(Window.Property(delay_buttons)) | !String.IsEmpty(Window.Property(enable_buttons))</enable>
            <width min="120">auto</width>
            <height>{{ vscale(55) }}</height>
            <font>font8</font>
            <align>center</align>
            <aligny>center</aligny>
            <textoffsetx>24</textoffsetx>
            <texturefocus colordiffuse="$INFO[Window(10000).Property(script.plex.menu.focus)]" border="12">script.plex/menu/row-focus-10.png</texturefocus>
            <texturenofocus colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]" border="12">script.plex/menu/row-focus-10.png</texturenofocus>
            <textcolor>DDFFFFFF</textcolor>
            <focusedcolor>FFFFFFFF</focusedcolor>
            <disabledcolor>55FFFFFF</disabledcolor>
            <label>$INFO[Window.Property(button.{{ n }})]</label>
        </control>
        {% endfor %}
    </control>
    <control type="grouplist">
        <posx>0</posx>
        <posy>0</posy>
        <width>600</width>
        <height>{{ vscale(55) }}</height>
        <align>center</align>
        <itemgap>6</itemgap>
        <orientation>horizontal</orientation>
        <scrolltime>0</scrolltime>
        {% for n, cid in ((0, 1001), (1, 1002), (2, 1003)) %}
        {% for neg, border_prop in (("", "menu.focus_border"), ("!", "menu.border")) %}
        <control type="button">
            <visible>!String.IsEmpty(Window.Property(button.{{ n }})) + {{ neg }}Control.HasFocus({{ cid }})</visible>
            <enable>false</enable>
            <width min="120">auto</width>
            <height>{{ vscale(55) }}</height>
            <font>font8</font>
            <align>center</align>
            <aligny>center</aligny>
            <textoffsetx>24</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus colordiffuse="$INFO[Window(10000).Property(script.plex.{{ border_prop }})]" border="12">script.plex/menu/row-border-10.png</texturenofocus>
            <textcolor>00000000</textcolor>
            <focusedcolor>00000000</focusedcolor>
            <disabledcolor>00000000</disabledcolor>
            <label>$INFO[Window.Property(button.{{ n }})]</label>
        </control>
        {% endfor %}
        {% endfor %}
    </control>
    </control>
</control>
{% endblock controls %}
