{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block controls %}
<!-- Full-height right-edge translucent slide-out drawer for SummaryDialog (info.py).
     Matches File info (script-plex-media_details_dialog.xml.tpl): active host menu.* palette
     (menu.surface fill, 1px left-edge menu.border hairline, left-edge drop shadow), zero
     full-screen dim, gated on initialized, and Visible/WindowClose slide animations gated on
     core.panel_crossfade. -->
<control type="group" id="200">
{% include "includes/drawer_panel.xml.tpl" %}
    {% include "includes/dlg_title.xml.tpl" with prop="title" %}
    <control type="label">
        <visible>!String.IsEmpty(Window.Property(subtitle))</visible>
        <posx>40</posx>
        <posy>{{ vscale(58) }}</posy>
        <width>560</width>
        <height>{{ vscale(30) }}</height>
        <font>font10</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFD2CCCE</textcolor>
        <scroll>true</scroll>
        <scrollspeed>15</scrollspeed>
        <label>[B]$INFO[Window.Property(subtitle)][/B]</label>
    </control>
    {% include "includes/menu_rule.xml.tpl" with visible="String.IsEmpty(Window.Property(subtitle))" & x=24 & y=vscale(66) & width=592 %}
    {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(Window.Property(subtitle))" & x=24 & y=vscale(96) & width=592 %}
    <control type="textbox">
        <visible>String.IsEmpty(Window.Property(subtitle))</visible>
        <posx>25</posx>
        <posy>{{ vscale(82) }}</posy>
        <pagecontrol>102</pagecontrol>
        <width>585</width>
        <height>{{ vscale(970) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFDDDDDD</textcolor>
        <label>$INFO[Window.Property(info)]</label>
    </control>
    <control type="textbox">
        <visible>!String.IsEmpty(Window.Property(subtitle))</visible>
        <posx>25</posx>
        <posy>{{ vscale(106) }}</posy>
        <pagecontrol>101</pagecontrol>
        <width>585</width>
        <height>{{ vscale(946) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFDDDDDD</textcolor>
        <label>$INFO[Window.Property(info)]</label>
    </control>
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(82) }}</posy>
        {% include "includes/menu_scrollbar.xml.tpl" with bar_id=102 & visible="String.IsEmpty(Window.Property(subtitle))" & x=616 & area=36 & inset=4 & height=vscale(970) & list_id="noop" %}
    </control>
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(106) }}</posy>
        {% include "includes/menu_scrollbar.xml.tpl" with bar_id=101 & visible="!String.IsEmpty(Window.Property(subtitle))" & x=616 & area=36 & inset=4 & height=vscale(946) & list_id="noop" %}
    </control>
</control>
{% endblock controls %}
