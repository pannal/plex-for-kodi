{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block headers %}
<!-- above the video player's OSD (script-plex-seek_dialog's 100): a dialog without a zorder draws
     beneath it, the OSD's gradients, buttons and bar over this -->
<zorder>101</zorder>
{% endblock %}
{% block controls %}
{% include "includes/option_card_frame.xml.tpl" with list_height=640 & row_height=64 & card_height=58 & line1_y=7 & line2_y=35 & frame_x=1484 & frame_y=149 & backdrop_height=696 & shadow_height=776 & list_width=400 & text_width=324 & backdrop_y=-46 & backdrop_width=424 & shadow_y=-86 & shadow_width=504 %}
<!-- Optional row-tracking detail card (Versions File details): tinted with active menu.* palette,
     gated on initialized + non-empty detail.title, positioned beside the focused row by
     SelectDialog.fitDetailCard() before properties arrive. -->
<control type="group" id="320">
    <visible>!String.IsEmpty(Window.Property(initialized)) + !String.IsEmpty(Window.Property(detail.title)) + String.IsEmpty(Window.Property(covered)) + !Window.IsVisible(subtitlesearch) + !Window.IsVisible(sliderdialog)</visible>
    <animation effect="fade" start="0" end="100" time="150">Visible</animation>
    <animation effect="fade" start="100" end="0" time="150">Hidden</animation>
    <posx>1016</posx>
    <posy>{{ vscale(149) }}</posy>
    <control type="image" id="322">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>520</width>
        <height>{{ vscale(200) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id=321 & border_id=324 & x=0 & y=0 & width=440 & height=vscale(120) %}
    <control type="label" id="325">
        <posx>20</posx>
        <posy>{{ vscale(16) }}</posy>
        <width>400</width>
        <height>{{ vscale(24) }}</height>
        <font>font20_title</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <scroll>true</scroll>
        <scrollspeed>20</scrollspeed>
        <label>$INFO[Window.Property(detail.title)]</label>
    </control>
    <control type="label" id="326">
        <visible>!String.IsEmpty(Window.Property(detail.tech))</visible>
        <posx>20</posx>
        <posy>{{ vscale(44) }}</posy>
        <width>400</width>
        <height>{{ vscale(22) }}</height>
        <font>font8</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>CCFFFFFF</textcolor>
        <scroll>true</scroll>
        <scrollspeed>20</scrollspeed>
        <label>$INFO[Window.Property(detail.tech)]</label>
    </control>
    <control type="textbox" id="323">
        <visible>!String.IsEmpty(Window.Property(detail.file))</visible>
        <posx>20</posx>
        <posy>{{ vscale(72) }}</posy>
        <width>400</width>
        <height>{{ vscale(36) }}</height>
        <font>font8</font>
        <align>left</align>
        <textcolor>99FFFFFF</textcolor>
        <scrolltime>200</scrolltime>
        <autoscroll delay="5000" time="4000" repeat="15000">true</autoscroll>
        <label>$INFO[Window.Property(detail.file)]</label>
    </control>
</control>
{% endblock controls %}
