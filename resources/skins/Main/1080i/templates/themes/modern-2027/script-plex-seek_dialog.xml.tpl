{% extends "base:script-plex-seek_dialog.xml.tpl" %}
{% block seek_osd %}

    <control type="group">
        <posx>0</posx>
        <posy>0</posy>
        <!-- Top/bottom shading: darkest at the screen edge, easing to nothing towards the centre
             (player-bar-fade.png is a white smoothstep alpha ramp; colordiffuse sets the edge darkness).
             Taller than the old flat 140px bars so the title and times still sit on most of the shade. -->
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>1920</width>
            <height>{{ vscale(240) }}</height>
            <texture>script.plex/player-bar-fade.png</texture>
            <colordiffuse>C0000000</colordiffuse>
        </control>
        <control type="image">
            <visible>String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))</visible>
            <posx>0</posx>
            <posy>{{ vscale(280) }}r</posy>
            <width>1920</width>
            <height>{{ vscale(280) }}</height>
            <texture flipy="true">script.plex/player-bar-fade.png</texture>
            <colordiffuse>C0000000</colordiffuse>
        </control>
    </control>

    <!-- Top-left title & subtitle on 4K OLED-safe corner grid: 32px 4K (16 XML) side margin,
         28px 4K (14 XML) top margin (y=14 title, y=51 subtitle). -->
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(14) }}</posy>
        <control type="label">
            <posx>16</posx>
            <posy>0</posy>
            <width>1540</width>
            <height>{{ vscale(36) }}</height>
            <font>font30_title</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>99FFFFFF</textcolor>
            <scroll>true</scroll>
            <scrollspeed>35</scrollspeed>
            <label>$INFO[Window.Property(osd.title)]</label>
        </control>
        <control type="label">
            <posx>16</posx>
            <posy>{{ vscale(37) }}</posy>
            <width>1540</width>
            <height>{{ vscale(30) }}</height>
            <font>font10</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>66FFFFFF</textcolor>
            <label>$INFO[Window.Property(osd.subtitle)]</label>
        </control>
    </control>

    <!-- Top-right Clock aligned to right=16 (32px 4K) and vertically aligned with title top (y=14), with
         "Ends at <time>" directly underneath at y=51 (aligned with subtitle). -->
    <control type="label">
        <right>16</right>
        <posy>{{ vscale(14) }}</posy>
        <width>260</width>
        <height>{{ vscale(36) }}</height>
        <font>font25_title</font>
        <align>right</align>
        <aligny>center</aligny>
        <textcolor>99FFFFFF</textcolor>
        <label>$INFO[System.Time]</label>
    </control>
    <control type="label">
        <visible>!String.IsEmpty(Window.Property(media.show_ends)) + !String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
        <right>16</right>
        <posy>{{ vscale(51) }}</posy>
        <width>320</width>
        <height>{{ vscale(30) }}</height>
        <font>font10</font>
        <align>right</align>
        <aligny>center</aligny>
        <textcolor>66FFFFFF</textcolor>
        <label>$INFO[Window.Property(time.ends_label)] $INFO[Player.FinishTime($INFO[Window.Property(time.fmt.ends)])]</label>
    </control>
    <control type="label">
        <visible>!String.IsEmpty(Window.Property(media.show_ends)) + String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
        <right>16</right>
        <posy>{{ vscale(51) }}</posy>
        <width>320</width>
        <height>{{ vscale(30) }}</height>
        <font>font10</font>
        <align>right</align>
        <aligny>center</aligny>
        <textcolor>66FFFFFF</textcolor>
        <label>$INFO[Window.Property(time.ends_label)] $INFO[Window.Property(time.end)]</label>
    </control>
    <control type="label">
        <visible>!String.IsEmpty(Window.Property(media.show_ends)) + !String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
        <right>16</right>
        <posy>{{ vscale(51) }}</posy>
        <width>320</width>
        <height>{{ vscale(30) }}</height>
        <font>font10</font>
        <align>right</align>
        <aligny>center</aligny>
        <textcolor>66FFFFFF</textcolor>
        <label>$INFO[Window.Property(time.ends_label)] $INFO[Window.Property(time.seek.end)]</label>
    </control>

    <!-- INLINE BAR TIMES: elapsed group 211 (default x=236 for 3 left buttons, 14px left of the seekbar) and
         remaining group 212 (default x=1668 for 3 right buttons, 14px right of the seekbar), optically centred
         on the 992..1034 inline bar. Modern2027SeekDialog.updateInlineLayout() repositions 211/212 dynamically
         when optional corner buttons are hidden. -->
    <control type="group">
        <visible>![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
        {% if core.panel_crossfade %}
        <animation effect="fade" start="0" end="100" time="180">Visible</animation>
        <animation effect="fade" start="100" end="0" time="180">Hidden</animation>
        {% endif %}
        <posx>0</posx>
        <posy>{{ vscale(80) }}r</posy>
        <control type="group" id="211">
            <posx>236</posx>
            <posy>0</posy>
            <control type="label">
                <visible>Player.HasVideo + !String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + String.IsEqual(Player.Time(hh),00) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>116</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>right</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <label>$INFO[Player.Time(m)]:$INFO[Player.Time(ss)]</label>
            </control>
            <control type="label">
                <visible>Player.HasVideo + !String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + !String.IsEqual(Player.Time(hh),00) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>116</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>right</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <label>$INFO[Player.Time(h:mm:ss)]</label>
            </control>
            <control type="label">
                <visible>String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>116</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>right</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <label>$INFO[Window.Property(time.current)]</label>
            </control>
            <control type="label">
                <visible>!String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>116</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>right</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <label>$INFO[Window.Property(time.seek.current)]</label>
            </control>
            <control type="grouplist">
                <visible>!String.IsEmpty(Window.Property(scan.active))</visible>
                <posx>-100</posx>
                <posy>{{ vscale(-28) }}</posy>
                <width>100</width>
                <height>{{ vscale(26) }}</height>
                <orientation>horizontal</orientation>
                <align>right</align>
                <itemgap>6</itemgap>
                <usecontrolcoords>true</usecontrolcoords>
                <control type="image">
                    <visible>String.IsEqual(Window.Property(scan.direction),forward)</visible>
                    <posy>{{ vscale(2) }}</posy>
                    <width>22</width>
                    <height>{{ vscale(22) }}</height>
                    <texture>script.plex/indicators/osd-scan-forward.png</texture>
                    <colordiffuse>E6FFFFFF</colordiffuse>
                </control>
                <control type="image">
                    <visible>String.IsEqual(Window.Property(scan.direction),back)</visible>
                    <posy>{{ vscale(2) }}</posy>
                    <width>22</width>
                    <height>{{ vscale(22) }}</height>
                    <texture>script.plex/indicators/osd-scan-back.png</texture>
                    <colordiffuse>E6FFFFFF</colordiffuse>
                </control>
                <control type="label">
                    <width>auto</width>
                    <height>{{ vscale(26) }}</height>
                    <font>font8</font>
                    <aligny>center</aligny>
                    <textcolor>E6FFFFFF</textcolor>
                    <label>$INFO[Window.Property(scan.label)]</label>
                </control>
            </control>
            <control type="label">
                <visible>Player.IsTempo + String.IsEmpty(Window.Property(scan.active))</visible>
                <posx>0</posx>
                <posy>{{ vscale(-28) }}</posy>
                <width>116</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>right</align>
                <aligny>center</aligny>
                <textcolor>99FFFFFF</textcolor>
                <label>$INFO[Player.PlaySpeed]x</label>
            </control>
        </control>
        <control type="group" id="212">
            <posx>1668</posx>
            <posy>0</posy>
            <control type="label">
                <visible>!String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>128</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <scroll>true</scroll>
                <label>$INFO[Window.Property(time.seek.left),-]$INFO[Window.Property(time.add)]</label>
            </control>
            <control type="label">
                <visible>Player.HasVideo + !String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + String.IsEqual(Player.TimeRemaining(hh),00) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>128</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <scroll>true</scroll>
                <label>-$INFO[Player.TimeRemaining(m)]:$INFO[Player.TimeRemaining(ss)]$INFO[Window.Property(time.add)]</label>
            </control>
            <control type="label">
                <visible>Player.HasVideo + !String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + !String.IsEqual(Player.TimeRemaining(hh),00) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>128</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <scroll>true</scroll>
                <label>$INFO[Player.TimeRemaining(h:mm:ss),-]$INFO[Window.Property(time.add)]</label>
            </control>
            <control type="label">
                <visible>String.IsEmpty(Window.Property(direct.play)) + String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>128</width>
                <height>{{ vscale(26) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>E6FFFFFF</textcolor>
                <label>$INFO[Window.Property(time.left),-]</label>
            </control>
        </control>
    </control>

    <!-- SEEKBAR: default x=250..1654 (width=1404 with all 6 buttons visible), expanding dynamically up to
         1584px via Modern2027SeekDialog.updateInlineLayout() as optional corner buttons hide. Track image
         209 uses a 9-slice border="4" pill and progress fills use masks/seekbar-mask-1496.png (midpoint of
         1404..1584). 8px tall at 71r (y=1009..1017, centred on the 992..1034 inline bar). -->
    <control type="group" id="213">
        <visible>![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
        {% if core.panel_crossfade %}
        <animation effect="fade" start="0" end="100" time="180">Visible</animation>
        <animation effect="fade" start="100" end="0" time="180">Hidden</animation>
        {% endif %}
        <posx>250</posx>
        <posy>{{ vscale(71) }}r</posy>
        <control type="image" id="209">
            <visible>String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))</visible>
            <posx>0</posx>
            <posy>0</posy>
            <width>1404</width>
            <height>{{ vscale(8) }}</height>
            <texture border="4">script.plex/masks/seekbar-mask-1496.png</texture>
            <colordiffuse>40FFFFFF</colordiffuse>
        </control>
        <control type="progress" id="206">
            <visible>!String.IsEmpty(Window.Property(show.buffer)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
            <description>Buffer</description>
            <posx>0</posx>
            <posy>0</posy>
            <width>1404</width>
            <height>{{ vscale(8) }}</height>
            <reveal>true</reveal>
            <texturebg>script.plex/transparent-6px.png</texturebg>
            <lefttexture>-</lefttexture>
            <midtexture diffuse="script.plex/masks/seekbar-mask-1496.png">script.plex/white-square-6px.png</midtexture>
            <righttexture>-</righttexture>
            <overlaytexture>-</overlaytexture>
            <colordiffuse>40FFFFFF</colordiffuse>
        </control>
        <!-- The buffer's rounded end (SeekDialog.setBarPercent() places it) -->
        <control type="image" id="210">
            <visible>!String.IsEmpty(Window.Property(show.buffer)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
            <posx>0</posx>
            <posy>2000</posy>
            <width>4</width>
            <height>{{ vscale(8) }}</height>
            <texture>script.plex/indicators/seekbar-cap.png</texture>
            <colordiffuse>40FFFFFF</colordiffuse>
        </control>
        <control type="progress" id="201">
            <visible>String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
            <description>Progressbar</description>
            <posx>0</posx>
            <posy>0</posy>
            <width>1404</width>
            <height>{{ vscale(8) }}</height>
            <reveal>true</reveal>
            <texturebg>script.plex/transparent-6px.png</texturebg>
            <lefttexture>-</lefttexture>
            <midtexture diffuse="script.plex/masks/seekbar-mask-1496.png">script.plex/white-square-6px.png</midtexture>
            <righttexture>-</righttexture>
            <overlaytexture>-</overlaytexture>
            <colordiffuse>FFE5A00D</colordiffuse>
        </control>
        <!-- The played portion's rounded end (SeekDialog.setBarPercent() places it) -->
        <control type="image" id="208">
            <visible>String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
            <posx>0</posx>
            <posy>2000</posy>
            <width>4</width>
            <height>{{ vscale(8) }}</height>
            <texture>script.plex/indicators/seekbar-cap.png</texture>
            <colordiffuse>FFE5A00D</colordiffuse>
        </control>
        <control type="progress" id="200">
            <visible>!String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
            <animation effect="fade" time="100" delay="100" end="100">Visible</animation>
            <description>Scrubber</description>
            <posx>0</posx>
            <posy>0</posy>
            <width>1404</width>
            <height>{{ vscale(8) }}</height>
            <reveal>true</reveal>
            <texturebg>script.plex/transparent-6px.png</texturebg>
            <lefttexture>-</lefttexture>
            <midtexture diffuse="script.plex/masks/seekbar-mask-1496.png">script.plex/white-square-6px.png</midtexture>
            <righttexture>-</righttexture>
            <overlaytexture>-</overlaytexture>
            <colordiffuse>FFE5A00D</colordiffuse>
        </control>
    </control>{% endblock %}
{% block seek_ppi_hidden_by %}{% endblock %}
{% block seek_cards %}<control type="group" id="300">
    <visible>!String.IsEmpty(Window.Property(has.bif)) + !String.IsEmpty(Window.Property(bif.image)) + !String.IsEmpty(Window.Property(button.seek)) + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
    <animation effect="fade" time="100" delay="100" end="100">Visible</animation>
    <posx>0</posx>
    <!-- 304x172 preview frame, 16px clear above the inline bar top (992): 992 - 16 - 172 = 804. -->
    <posy>{{ vscale(804) }}</posy>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>304</width>
        <height>{{ vscale(172) }}</height>
        <texture>script.plex/masks/ar16x9-mask-300.png</texture>
        <colordiffuse>FF000000</colordiffuse>
    </control>
    <control type="image">
        <posx>2</posx>
        <posy>{{ vscale(2) }}</posy>
        <width>300</width>
        <height>{{ vscale(168) }}</height>
        <fadetime>10</fadetime>
        <texture diffuse="script.plex/masks/ar16x9-mask-300.png">$INFO[Window.Property(bif.image)]</texture>
        <aspectratio scalediffuse="false">keep</aspectratio>
    </control>
</control>
<control type="group" id="801">
    <!-- This is the OSD with buttons -->
    <visible>!String.IsEmpty(Window.Property(show.OSD)) + !Window.IsVisible(osdvideosettings) + !Window.IsVisible(osdaudiosettings) + !Window.IsVisible(osdsubtitlesettings) + !Window.IsVisible(subtitlesearch) + !Window.IsActive(playerprocessinfo) + !Window.IsActive(selectdialog) + !Window.IsVisible(osdcmssettings)</visible>
    <animation effect="fade" time="200" delay="200" end="0">Hidden</animation>

    <!-- Single ultra-low inline bottom bar (x=16..1904, y=992..1034, 32px 4K side margin):
         [Prev] [Pause/Play] [Next]  6:49  ====o====  -41:55  [VS10] [CC] [Settings]
         All 6 buttons share theme.osd_row's uniform 42x42 box with 3px cluster spacing, borderless
         idle state, crisp white icons, and neutral translucent bordered focus pill. Left/Right chains
         round-robin across all 6 buttons (hidden buttons skipped along their onleft/onright chain);
         Up reaches Skip pill (791) or closes OSD; Down returns to timeline (100). -->
    <control type="group" id="400">
        <visible allowhiddenfocus="true">![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
        {% if core.panel_crossfade %}
        <animation effect="fade" start="0" end="100" time="180">Visible</animation>
        <animation effect="fade" start="100" end="0" time="180">Hidden</animation>
        {% endif %}
        <posx>0</posx>
        <posy>{{ vscale(88) }}r</posy>
        <width>1920</width>
        <height>{{ theme.osd_row.buttons.height|vscale }}</height>
        <control type="grouplist" id="450">
            <defaultcontrol>406</defaultcontrol>
            <posx>16</posx>
            <posy>0</posy>
            <width>132</width>
            <height>{{ theme.osd_row.buttons.height|vscale }}</height>
            <align>left</align>
            <itemgap>{{ theme.osd_row.itemgap }}</itemgap>
            <orientation>horizontal</orientation>
            <usecontrolcoords>true</usecontrolcoords>
            {% include "includes/osd_button.xml.tpl" with id=404 & icon="previous" & prop="nav.previous" & onleft=403 & onright=406 & onup=791 & ondown=100 %}
            {% include "includes/osd_button.xml.tpl" with id=406 & icon="pause" & alt_icon="play" & usealt="Player.Paused | Player.Forwarding | Player.Rewinding" & prop="" & onleft=404 & onright=409 & onup=791 & ondown=100 %}
            {% include "includes/osd_button.xml.tpl" with id=409 & icon="next" & prop="nav.next" & onleft=406 & onright=413 & onup=791 & ondown=100 %}
        </control>
        <control type="grouplist" id="460">
            <defaultcontrol>403</defaultcontrol>
            <right>16</right>
            <posy>0</posy>
            <width>132</width>
            <height>{{ theme.osd_row.buttons.height|vscale }}</height>
            <align>right</align>
            <itemgap>{{ theme.osd_row.itemgap }}</itemgap>
            <orientation>horizontal</orientation>
            <usecontrolcoords>true</usecontrolcoords>
            {% for cid, icon, prop, left, right in ((413, "vs10", "nav.vs10", 409, 412), (412, "subtitle", "nav.quick_subtitles", 413, 403), (403, "settings", "", 412, 404)) %}
            {% include "includes/osd_button.xml.tpl" with id=cid & icon=icon & prop=prop & onleft=left & onright=right & onup=791 & ondown=100 %}
            {% endfor %}
        </control>
    </control>

    <!-- Timeline focus target over the dynamic seekbar (default 250..1654, width=1404; updated by
         Modern2027SeekDialog.updateInlineLayout()). Full 42px height without static hitrect so setWidth()
         expands both focus and mouse click area across the entire bar. -->
    <control type="group" id="101">
        <posx>250</posx>
        <posy>{{ vscale(71) }}r</posy>
        <control type="button" id="100">
            <posx>0</posx>
            <posy>{{ vscale(-17) }}</posy>
            <width>1404</width>
            <height>{{ vscale(42) }}</height>
            <onup>403</onup>
            <ondown>501</ondown>
            <onleft>noop</onleft>
            <onright>noop</onright>
            <texturefocus>-</texturefocus>
            <texturenofocus>-</texturenofocus>
        </control>
    </control>

    <!-- 1-press slide-up card drawers (Chapters 501, Play queue 511) - see includes/osd_card_row.xml.tpl. -->
    {% include "includes/osd_card_row.xml.tpl" with group_id=500 & list_id=501 & label_prop="chapters.label" & enable_prop="has.chapters" & onup=100 & ondown=511 & letterbox=True %}
    {% include "includes/osd_card_row.xml.tpl" with group_id=510 & list_id=511 & label_prop="queue.label" & enable_prop="has.queue" & onup=501 & ondown="noop" & letterbox=False %}

    <!-- Centered skinny 26px bordered pills with downward chevron directly below the inline bar (y=1042..1068,
         12 XML / 24px 4K bottom OLED shift clearance), conditionally shown for Chapters and Play queue. -->
    <control type="group" id="520">
        <visible>![Control.HasFocus(501) | Control.HasFocus(511)] + !Control.HasFocus(800) + [!String.IsEmpty(Window.Property(has.chapters)) | !String.IsEmpty(Window.Property(has.queue))]</visible>
        {% if core.panel_crossfade %}
        <animation effect="fade" start="0" end="100" time="180">Visible</animation>
        <animation effect="fade" start="100" end="0" time="180">Hidden</animation>
        {% endif %}
        <control type="grouplist">
            <posx>0</posx>
            <posy>{{ vscale(38) }}r</posy>
            <width>1920</width>
            <height>{{ vscale(26) }}</height>
            <align>center</align>
            <itemgap>10</itemgap>
            <orientation>horizontal</orientation>
            {% for prop, label_prop, pill_w in (("has.chapters", "chapters.label", 148), ("has.queue", "queue.label", 176)) %}
            <control type="group">
                <visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>
                <width>{{ pill_w }}</width>
                <height>{{ vscale(26) }}</height>
                <control type="image">
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>{{ pill_w }}</width>
                    <height>{{ vscale(26) }}</height>
                    <texture border="10">script.plex/menu/row-focus-10.png</texture>
                    <colordiffuse>CC1E1E22</colordiffuse>
                </control>
                <control type="image">
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>{{ pill_w }}</width>
                    <height>{{ vscale(26) }}</height>
                    <texture border="10">script.plex/menu/row-border-10.png</texture>
                    <colordiffuse>30FFFFFF</colordiffuse>
                </control>
                <control type="grouplist">
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>{{ pill_w }}</width>
                    <height>{{ vscale(26) }}</height>
                    <align>center</align>
                    <orientation>horizontal</orientation>
                    <itemgap>6</itemgap>
                    <usecontrolcoords>true</usecontrolcoords>
                    <control type="label">
                        <width min="1" max="{{ pill_w - 30 }}">auto</width>
                        <height>{{ vscale(26) }}</height>
                        <font>font8</font>
                        <aligny>center</aligny>
                        <scroll>false</scroll>
                        <textcolor>D9FFFFFF</textcolor>
                        <label>$INFO[Window.Property({{ label_prop }})]</label>
                    </control>
                    <control type="image">
                        <posy>{{ vscale(8) }}</posy>
                        <width>10</width>
                        <height>{{ vscale(10) }}</height>
                        <aspectratio>keep</aspectratio>
                        <texture>script.plex/indicators/angle-small-down.png</texture>
                        <colordiffuse>99FFFFFF</colordiffuse>
                    </control>
                </control>
            </control>
            {% endfor %}
        </control>
    </control>

    <!-- Matching compact 26px upward-chevron pills beneath left (521) and right (522) corner button clusters,
         aligned on the same y=1042..1068 bottom hint strip. Shown only while timeline 100 has focus so pressing
         Up to reach the inline buttons is unmistakable; dynamically centered under visible buttons by Python. -->
    {% for pill_id, default_x in ((521, 61), (522, 1817)) %}
    <control type="group" id="{{ pill_id }}">
        <visible>Control.HasFocus(100) + ![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
        {% if core.panel_crossfade %}
        <animation effect="fade" start="0" end="100" time="180">Visible</animation>
        <animation effect="fade" start="100" end="0" time="180">Hidden</animation>
        {% endif %}
        <posx>{{ default_x }}</posx>
        <posy>{{ vscale(38) }}r</posy>
        <width>42</width>
        <height>{{ vscale(26) }}</height>
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>42</width>
            <height>{{ vscale(26) }}</height>
            <texture border="10">script.plex/menu/row-focus-10.png</texture>
            <colordiffuse>CC1E1E22</colordiffuse>
        </control>
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>42</width>
            <height>{{ vscale(26) }}</height>
            <texture border="10">script.plex/menu/row-border-10.png</texture>
            <colordiffuse>30FFFFFF</colordiffuse>
        </control>
        <control type="image">
            <posx>16</posx>
            <posy>{{ vscale(8) }}</posy>
            <width>10</width>
            <height>{{ vscale(10) }}</height>
            <aspectratio>keep</aspectratio>
            <texture flipy="true">script.plex/indicators/angle-small-down.png</texture>
            <colordiffuse>B3FFFFFF</colordiffuse>
        </control>
    </control>
    {% endfor %}
</control>
<!-- SEEK MARKER: white dot centred on the 71r (y=1009..1017) seekbar -> y=1002..1024 (78r). -->
<control type="group" id="202">
    <visible>[Control.HasFocus(100) | !String.IsEmpty(Window.Property(button.seek))] + [String.IsEmpty(Window.Property(no.osd.hide_info)) | !String.IsEmpty(Window.Property(show.OSD))]</visible>
    <animation effect="fade" time="100" delay="100" end="100">Visible</animation>
    <posx>0</posx>
    <posy>{{ vscale(78) }}r</posy>
    <control type="image">
        <posx>-17</posx>
        <posy>{{ vscale(-4) }}</posy>
        <width>34</width>
        <height>{{ vscale(34) }}</height>
        <texture>script.plex/indicators/seek-marker-shadow.png</texture>
        <colordiffuse>99000000</colordiffuse>
    </control>
    <control type="image">
        <posx>-11</posx>
        <posy>0</posy>
        <width>22</width>
        <height>{{ vscale(22) }}</height>
        <texture>script.plex/indicators/seek-marker.png</texture>
        <colordiffuse>FFFFFFFF</colordiffuse>
    </control>
</control>

<!-- SKIP MARKER BUTTON: neutral translucent dark bordered pill (height=38px) with gold skip icon and
     crisp white label anchored at right=16 (32px 4K) directly above the inline bar (y=944..982, 10px above
     bar top at 992). Without the OSD (and not seeking), slides down 52px so its foot rests at 1034. -->
<control type="group">
    <visible>!String.IsEmpty(Window.Property(initialized))</visible>
    <right>16</right>
    <posy>{{ vscale(136) }}r</posy>
    <width>1670</width>
    <height>{{ vscale(92) }}</height>
    <control type="grouplist" id="790">
        <ondown>403</ondown>
        <right>0</right>
        <top>0</top>
        <width>1670</width>
        <height>{{ vscale(92) }}</height>
        <align>right</align>
        <orientation>horizontal</orientation>
        <control type="button" id="791">
            <visible>[[!String.IsEmpty(Window.Property(show.markerSkip)) + String.IsEmpty(Window.Property(show.markerSkip_OSDOnly))] | [!String.IsEmpty(Window.Property(show.markerSkip_OSDOnly)) + !String.IsEmpty(Window.Property(show.OSD))]] + ![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
            <animation effect="fade" start="0" end="100" time="200">Visible</animation>
            <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
            <ondown>403</ondown>
            <animation type="Conditional" condition="String.IsEmpty(Window.Property(show.OSD)) + !Window.IsVisible(seekbar) + String.IsEmpty(Window.Property(button.seek))" reversible="true">
                <effect type="slide" end="0,{{ vscale(52) }}" time="100" delay="100"></effect>
            </animation>
            <width>auto</width>
            <height>{{ vscale(38) }}</height>
            <align>right</align>
            <right>0</right>
            <top>0</top>
            <texturefocus colordiffuse="E03A3A40" border="12">script.plex/menu/row-focus-10.png</texturefocus>
            <texturenofocus colordiffuse="CC1E1E22" border="12">script.plex/menu/row-focus-10.png</texturenofocus>
            <textoffsetx>29</textoffsetx>
            <aligny>center</aligny>
            <font>font10</font>
            <textcolor>FFFFFFFF</textcolor>
            <focusedcolor>FFFFFFFF</focusedcolor>
            <label>$INFO[Window.Property(skipMarkerName)]</label>
        </control>
    </control>
    <!-- Gold skip glyph overlay positioned inside button 791's left margin, tracking auto width and slide -->
    <control type="grouplist">
        <visible>[[!String.IsEmpty(Window.Property(show.markerSkip)) + String.IsEmpty(Window.Property(show.markerSkip_OSDOnly))] | [!String.IsEmpty(Window.Property(show.markerSkip_OSDOnly)) + !String.IsEmpty(Window.Property(show.OSD))]] + ![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
        <animation effect="fade" start="0" end="100" time="200">Visible</animation>
        <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
        <animation type="Conditional" condition="String.IsEmpty(Window.Property(show.OSD)) + !Window.IsVisible(seekbar) + String.IsEmpty(Window.Property(button.seek))" reversible="true">
            <effect type="slide" end="0,{{ vscale(52) }}" time="100" delay="100"></effect>
        </animation>
        <right>0</right>
        <top>0</top>
        <width>1670</width>
        <height>{{ vscale(92) }}</height>
        <align>right</align>
        <orientation>horizontal</orientation>
        <usecontrolcoords>true</usecontrolcoords>
        <control type="group">
            <width>22</width>
            <height>{{ vscale(38) }}</height>
            <control type="image">
                <posx>0</posx>
                <posy>{{ vscale(12) }}</posy>
                <width>14</width>
                <height>{{ vscale(14) }}</height>
                <aspectratio>keep</aspectratio>
                <texture>script.plex/modern-2027/buttons/player/osd/skip-marker.png</texture>
                <colordiffuse>FFE5A00D</colordiffuse>
            </control>
        </control>
        <control type="label">
            <width>auto</width>
            <height>{{ vscale(38) }}</height>
            <font>font10</font>
            <textcolor>00000000</textcolor>
            <shadowcolor>00000000</shadowcolor>
            <label>$INFO[Window.Property(skipMarkerName)]</label>
        </control>
        <control type="group">
            <width>29</width>
            <height>{{ vscale(38) }}</height>
        </control>
    </control>
    <!-- 1px hairline border matching button 791's auto width and slide animation -->
    <control type="grouplist">
        <right>0</right>
        <top>0</top>
        <width>1670</width>
        <height>{{ vscale(92) }}</height>
        <align>right</align>
        <orientation>horizontal</orientation>
        <control type="button">
            <enable>false</enable>
            <visible>!Control.HasFocus(791) + [[!String.IsEmpty(Window.Property(show.markerSkip)) + String.IsEmpty(Window.Property(show.markerSkip_OSDOnly))] | [!String.IsEmpty(Window.Property(show.markerSkip_OSDOnly)) + !String.IsEmpty(Window.Property(show.OSD))]] + ![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
            <animation effect="fade" start="0" end="100" time="200">Visible</animation>
            <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
            <animation type="Conditional" condition="String.IsEmpty(Window.Property(show.OSD)) + !Window.IsVisible(seekbar) + String.IsEmpty(Window.Property(button.seek))" reversible="true">
                <effect type="slide" end="0,{{ vscale(52) }}" time="100" delay="100"></effect>
            </animation>
            <width>auto</width>
            <height>{{ vscale(38) }}</height>
            <align>right</align>
            <right>0</right>
            <top>0</top>
            <texturefocus>-</texturefocus>
            <texturenofocus colordiffuse="38FFFFFF" border="12">script.plex/menu/row-border-10.png</texturenofocus>
            <textoffsetx>29</textoffsetx>
            <aligny>center</aligny>
            <font>font10</font>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <label>$INFO[Window.Property(skipMarkerName)]</label>
        </control>
    </control>
    <control type="grouplist">
        <right>0</right>
        <top>0</top>
        <width>1670</width>
        <height>{{ vscale(92) }}</height>
        <align>right</align>
        <orientation>horizontal</orientation>
        <control type="button">
            <enable>false</enable>
            <visible>Control.HasFocus(791) + [[!String.IsEmpty(Window.Property(show.markerSkip)) + String.IsEmpty(Window.Property(show.markerSkip_OSDOnly))] | [!String.IsEmpty(Window.Property(show.markerSkip_OSDOnly)) + !String.IsEmpty(Window.Property(show.OSD))]] + ![Control.HasFocus(501) | Control.HasFocus(511)]</visible>
            <animation effect="fade" start="0" end="100" time="200">Visible</animation>
            <animation effect="fade" start="100" end="0" time="200">Hidden</animation>
            <animation type="Conditional" condition="String.IsEmpty(Window.Property(show.OSD)) + !Window.IsVisible(seekbar) + String.IsEmpty(Window.Property(button.seek))" reversible="true">
                <effect type="slide" end="0,{{ vscale(52) }}" time="100" delay="100"></effect>
            </animation>
            <width>auto</width>
            <height>{{ vscale(38) }}</height>
            <align>right</align>
            <right>0</right>
            <top>0</top>
            <texturefocus>-</texturefocus>
            <texturenofocus colordiffuse="59FFFFFF" border="12">script.plex/menu/row-border-10.png</texturenofocus>
            <textoffsetx>29</textoffsetx>
            <aligny>center</aligny>
            <font>font10</font>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <label>$INFO[Window.Property(skipMarkerName)]</label>
        </control>
    </control>
</control>{% endblock %}
