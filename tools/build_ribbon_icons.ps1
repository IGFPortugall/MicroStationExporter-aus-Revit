$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
public static class DgnBridgeIcons {
    static PointF[] Points(params float[] values) {
        PointF[] points = new PointF[values.Length / 2];
        for (int i=0; i<points.Length; i++) points[i] = new PointF(values[i*2],values[i*2+1]);
        return points;
    }
    public static void Write(string path, string kind, bool dark) {
        using (Bitmap large = new Bitmap(128,128,PixelFormat.Format32bppArgb))
        using (Graphics g = Graphics.FromImage(large)) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.ScaleTransform(4,4);
            Color color = kind == "export" ? Color.FromArgb(17,119,169) :
                          kind == "prepare" ? Color.FromArgb(199,119,17) :
                          kind == "solid" ? Color.FromArgb(25,137,104) : Color.FromArgb(115,76,171);
            if (dark) color = ControlPaintLight(color);
            using (Brush background = new SolidBrush(color))
            using (Pen white = new Pen(Color.White,1.8f))
            using (Brush fill = new SolidBrush(Color.White)) {
                white.StartCap = white.EndCap = LineCap.Round;
                white.LineJoin = LineJoin.Round;
                using (GraphicsPath outline = new GraphicsPath()) {
                    outline.AddArc(1,1,8,8,180,90); outline.AddArc(23,1,8,8,270,90);
                    outline.AddArc(23,23,8,8,0,90); outline.AddArc(1,23,8,8,90,90);
                    outline.CloseFigure(); g.FillPath(background,outline);
                }
                if (kind == "prepare") {
                    g.DrawLines(white,Points(10,6,7,6,7,27,25,27,25,6,22,6));
                    g.DrawRectangle(white,11,4,10,5);
                    g.DrawLines(white,Points(10,14,12,16,15,12));
                    g.DrawLine(white,18,14,22,14);
                    g.DrawLines(white,Points(10,22,12,24,15,20));
                    g.DrawLine(white,18,22,22,22);
                } else {
                    g.DrawPolygon(white,Points(6,9,15,4,24,9,24,19,15,24,6,19));
                    g.DrawLines(white,Points(6,9,15,14,24,9));
                    g.DrawLine(white,15,14,15,24);
                    g.FillEllipse(background,16,16,15,15);
                    if (kind == "export") {
                        using(Pen arrow = new Pen(Color.White,2.7f)) {
                            arrow.StartCap = arrow.EndCap = LineCap.Round;
                            g.DrawLine(arrow,18,23,28,23);
                            g.DrawLines(arrow,Points(24,19,28,23,24,27));
                        }
                    } else if (kind == "solid") {
                        g.DrawLines(white,Points(18,23,22,27,29,18));
                    } else {
                        g.DrawEllipse(white,17,17,8,8);
                        g.DrawLine(white,24,24,29,29);
                    }
                }
            }
            using(Bitmap icon = new Bitmap(32,32,PixelFormat.Format32bppArgb))
            using(Graphics small = Graphics.FromImage(icon)) {
                small.InterpolationMode = InterpolationMode.HighQualityBicubic;
                small.DrawImage(large,new Rectangle(0,0,32,32));
                icon.Save(path,ImageFormat.Png);
            }
        }
    }
    static Color ControlPaintLight(Color c) {
        return Color.FromArgb(Math.Min(255,c.R+14),Math.Min(255,c.G+14),Math.Min(255,c.B+14));
    }
}
'@
$taskPanel = Join-Path (Split-Path $PSScriptRoot -Parent) 'pyrevit\DgnBridge.extension\DGN Bridge.tab\Export.panel'
$taskIcons = @{
    'DGN exportieren.pushbutton' = 'export'
    'Export vorbereiten.pushbutton' = 'prepare'
    'IFC Koerpertest.pushbutton' = 'test'
    'DGN Solidtest.pushbutton' = 'solid'
}
foreach ($taskName in $taskIcons.Keys) {
    $taskBundle = Join-Path $taskPanel $taskName
    [DgnBridgeIcons]::Write((Join-Path $taskBundle 'icon.png'),$taskIcons[$taskName],$false)
    [DgnBridgeIcons]::Write((Join-Path $taskBundle 'icon.dark.png'),$taskIcons[$taskName],$true)
    Write-Output $taskName
}
