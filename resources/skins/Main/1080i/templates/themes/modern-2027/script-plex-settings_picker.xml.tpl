{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block controls %}
<!-- The add-on's Settings (settings.SettingsPickerDialog): the option picker (script-plex-settings_select_dialog's
     frame) beside the sidebar, as the Libraries picker - its sections, a section's settings and a setting's
     values, each opened over the one before - with the focused row's help in a panel to its right. -->
{% include "includes/option_card_frame.xml.tpl" with settings_tree=True & list_height=640 & row_height=64 & card_height=58 & line1_y=7 & line2_y=35 & frame_x=1484 & frame_y=88 & backdrop_height=696 & shadow_height=776 & list_width=400 & text_width=324 & backdrop_y=-46 & backdrop_width=424 & shadow_y=-86 & shadow_width=504 %}
<!-- The focused row's description: shown while it has one, and while no picker of these is open over this one
     ('covered'), whose own panel is in its place. 20 right of the 424-wide frame beside the sidebar (325-749 -> 769),
     positioned dynamically beside the focused row by SettingsPickerDialog.fitDescription() and tinted with the dialog's
     active menu.* palette. The text is a window property, not the focused item's, so that fitDescription() sizes and
     positions the card before the text arrives: a textbox lays out its lines when its text changes, so a box resized
     after that showed the previous row's number of lines. -->
<control type="group" id="300">
    <visible>!String.IsEmpty(Window.Property(initialized)) + !String.IsEmpty(Window.Property(description)) + String.IsEmpty(Window.Property(about.value)) + String.IsEmpty(Window.Property(covered))</visible>
    <animation effect="fade" start="0" end="100" time="150">Visible</animation>
    <animation effect="fade" start="100" end="0" time="150">Hidden</animation>
    <posx>769</posx>
    <posy>{{ vscale(42) }}</posy>
    <control type="image" id="302">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>580</width>
        <height>{{ vscale(148) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id=301 & border_id=304 & x=0 & y=0 & width=500 & height=vscale(68) %}
    <control type="textbox" id="303">
        <posx>25</posx>
        <posy>{{ vscale(20) }}</posy>
        <width>450</width>
        <height>{{ vscale(32) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFDDDDDD</textcolor>
        <scrolltime>200</scrolltime>
        <autoscroll delay="5000" time="4000" repeat="15000">true</autoscroll>
        <label>$INFO[Window.Property(description)]</label>
    </control>
</control>
<control type="group" id="310">
    <visible>!String.IsEmpty(Window.Property(initialized)) + !String.IsEmpty(Window.Property(about.value)) + String.IsEmpty(Window.Property(covered))</visible>
    <animation effect="fade" start="0" end="100" time="150">Visible</animation>
    <posx>769</posx>
    <posy>{{ vscale(42) }}</posy>
    <control type="image">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>580</width>
        <height>{{ vscale(148) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id="" & border_id="" & x=0 & y=0 & width=500 & height=vscale(68) %}
    <control type="label">
        <posx>25</posx>
        <width>450</width>
        <height>{{ vscale(68) }}</height>
        <font>font10</font>
        <aligny>center</aligny>
        <textcolor>FFDDDDDD</textcolor>
        <scroll>true</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(about.value)]</label>
    </control>
</control>
{% endblock controls %}