{# Edition, remaining-time, and unavailable chips for metadata rows (pp_meta_row and episodes).
   Parameters: source (property prefix: "Window.Property" or "Container(400).ListItem.Property"). #}
<control type="grouplist">
    <visible>!String.IsEmpty({{ source }}(edition)) + String.IsEmpty({{ source }}(unavailable))</visible>
    <posx>23</posx>
    <width>900</width>
    <height>{{ vscale(30) }}</height>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <control type="group">
        <width>20</width>
        <height>{{ vscale(30) }}</height>
        <control type="button">
            <enable>false</enable>
            <width min="32" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>center</align>
            <aligny>top</aligny>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>10</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]">script.plex/menu/row-focus-10.png</texturenofocus>
            <label>$INFO[{{ source }}(edition)]</label>
        </control>
        <control type="button">
            <enable>false</enable>
            <width min="32" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>center</align>
            <aligny>top</aligny>
            <disabledcolor>FFD2CCCE</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>10</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.border)]">script.plex/menu/row-border-10.png</texturenofocus>
            <label>$INFO[{{ source }}(edition)]</label>
        </control>
    </control>
    <control type="label">
        <width min="12" max="400">auto</width>
        <height>{{ vscale(30) }}</height>
        <font>font20</font>
        <textcolor>00000000</textcolor>
        <shadowcolor>00000000</shadowcolor>
        <label>$INFO[{{ source }}(edition)]</label>
    </control>
</control>
<control type="grouplist">
    <visible>!String.IsEmpty({{ source }}(remainingTime)) + String.IsEmpty({{ source }}(unavailable))</visible>
    <!-- The fields' own 23px gap (the inner grouplist's itemgap above). -->
    <posx>23</posx>
    <posy>0</posy>
    <width>900</width>
    <height>{{ vscale(30) }}</height>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <control type="group">
        <width>42</width>
        <height>{{ vscale(30) }}</height>
        <control type="button">
            <enable>false</enable>
            <width min="43" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>left</align>
            <aligny>center</aligny>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>21</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]">script.plex/menu/row-focus-10.png</texturenofocus>
            <label>$INFO[{{ source }}(remainingTime)]</label>
        </control>
        <control type="button">
            <enable>false</enable>
            <width min="43" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>left</align>
            <aligny>center</aligny>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>21</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.trigger_border)]">script.plex/menu/row-border-10.png</texturenofocus>
            <label>$INFO[{{ source }}(remainingTime)]</label>
        </control>
        <control type="image">
            <posx>10</posx>
            <posy>{{ vscale(7) }}</posy>
            <width>16</width>
            <height>{{ vscale(16) }}</height>
            <aspectratio>keep</aspectratio>
            <texture colordiffuse="E6FFFFFF">script.plex/media_info_pills/clock.png</texture>
        </control>
        <control type="label">
            <posx>32</posx>
            <posy>0</posy>
            <width min="12" max="378">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFF2F2F4</textcolor>
            <shadowcolor>00000000</shadowcolor>
            <label>$INFO[{{ source }}(remainingTime)]</label>
        </control>
    </control>
    <control type="label">
        <width min="12" max="378">auto</width>
        <height>{{ vscale(30) }}</height>
        <font>font20</font>
        <textcolor>00000000</textcolor>
        <shadowcolor>00000000</shadowcolor>
        <label>$INFO[{{ source }}(remainingTime)]</label>
    </control>
</control>
<control type="grouplist">
    <visible>!String.IsEmpty({{ source }}(unavailable))</visible>
    <posx>0</posx>
    <width>900</width>
    <height>{{ vscale(30) }}</height>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <control type="group">
        <width>20</width>
        <height>{{ vscale(30) }}</height>
        <control type="button">
            <enable>false</enable>
            <width min="32" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>center</align>
            <aligny>top</aligny>
            <disabledcolor>00000000</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>10</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="FFAC3223">script.plex/menu/row-focus-10.png</texturenofocus>
            <label>$ADDON[{{ core.addon_id }} 32312]</label>
        </control>
        <control type="button">
            <enable>false</enable>
            <width min="32" max="420">auto</width>
            <height>{{ vscale(30) }}</height>
            <font>font20</font>
            <align>center</align>
            <aligny>top</aligny>
            <disabledcolor>FFFFFFFF</disabledcolor>
            <shadowcolor>00000000</shadowcolor>
            <textoffsetx>10</textoffsetx>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="66FF8A7A">script.plex/menu/row-border-10.png</texturenofocus>
            <label>$ADDON[{{ core.addon_id }} 32312]</label>
        </control>
    </control>
    <control type="label">
        <width min="12" max="400">auto</width>
        <height>{{ vscale(30) }}</height>
        <font>font20</font>
        <textcolor>00000000</textcolor>
        <shadowcolor>00000000</shadowcolor>
        <label>$ADDON[{{ core.addon_id }} 32312]</label>
    </control>
</control>
