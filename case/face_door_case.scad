// Face door: 3D printable case
//
// Holds a Raspberry Pi Zero 2 W plugged behind a 3.5" SPI LCD (ILI9486 + ADS7846 touch,
// Pi 3 HAT size, the "piscreen" overlay). The Intelbras USB webcam sits on the flat top
// (bolted to the top with a captive 1/4"-20 bolt into its tripod thread).
//
//   front  : face-down print, no supports. Bezel, walls, LCD stops, screw bosses.
//   back   : flat print, outer face down. Posts that press the Pi Zero and the LCD forward,
//            vents, wall keyholes. 4 x M3 x 10 self-tapping screws close the case.
//   testfit: first 3.5 mm of the front, to check the LCD fit and window in ~25 min.
//
// Front view coordinates: x right, y up, z from the front face into the case.
// "LCD coordinates" are measured on the LCD board from its bottom-left corner,
// seen from the screen side with the 40-pin header at the top.
//
// Render one part:  openscad -D 'part="front"' -o front.stl face_door_case.scad

/* [Part] */
part = "assembly"; // [assembly, section, front, back, testfit, print, collisions, piece, exploded]

/* [LCD board: measure yours] */
lcd_pcb = [85.6, 56.0];          // board outline
lcd_pcb_t = 1.6;                 // board thickness
lcd_glass_h = 4.5;               // board front face -> touch surface
lcd_aa = [73.4, 49.0];           // visible (active) area of the display
lcd_aa_center = [42.8, 28.0];    // centre of the active area, LCD coordinates
lcd_holes = [[3.5, 3.5], [61.5, 3.5], [3.5, 52.5], [61.5, 52.5]]; // Pi 3 pattern

/* [Raspberry Pi Zero 2 W] */
zero = [65, 30];
zero_t = 1.2;
header_gap = 11;                 // LCD board back -> Zero top face (female 8.5 + male spacer 2.5)
zero_holes = [[3.5, 3.5], [61.5, 3.5], [3.5, 26.5], [61.5, 26.5]];
zero_power_x = 54.0;             // PWR micro-USB, from the Zero's left edge
zero_usb_x = 41.4;               // USB (OTG) micro-USB
zero_sd_y = 16.9;                // micro-SD slot centre, left edge
pin_clear = 2.5;                 // Zero back -> back cover (header solder joints)

/* [Case] */
wall = 2.2;
top_wall = 3.0;
front_t = 2.0;                   // bezel thickness
back_t = 3.0;
clr = 0.3;                       // gap around the LCD board
chin = 38;                       // room under the LCD for the OTG adapter and the plugs
band = 7;                        // room above the LCD for the top screws
corner_r = 4;
edge_chamfer = 0.8;
window_margin = 1.0;             // window larger than the active area, per side
window_chamfer = 1.2;
boss_d = 6.5;
screw_pilot = 2.5;               // M3 self-tapping into PLA/PETG
screw_clear = 3.4;
screw_head = 6.0;
cable_w = 6;                     // cable slots (power at the bottom, camera at the top)
cable_slot_h = 12;
camera_mount = true;             // captive 1/4"-20 bolt in a T-slot under the top wall
bolt_head_af = 11.1;             // 1/4" hex head across flats (7/16")
bolt_head_h = 4.4;
keyholes = true;                 // wall mounting from the back
lcd_posts = true;                // back posts that also press the LCD's two lower holes

$fn = 48;

// ---------- derived ----------
W = lcd_pcb.x + 2 * (wall + clr);
H = wall + chin + lcd_pcb.y + clr + band + top_wall;
pcb0 = [wall + clr, wall + chin];                  // LCD board bottom-left, case coordinates
zero0 = pcb0 + [0, lcd_pcb.y - zero.y];            // the Zero hangs on the header, top-left aligned
cav_top = H - top_wall;
z_pcb_front = front_t + lcd_glass_h;
z_pcb_back = z_pcb_front + lcd_pcb_t;
z_zero_top = z_pcb_back + header_gap;
z_zero_back = z_zero_top + zero_t;
D = z_zero_back + pin_clear;                        // front shell depth
top_y = cav_top - boss_d / 2;
screws = [[wall + boss_d / 2 - 0.05, wall + boss_d / 2 - 0.05],
          [W - wall - boss_d / 2 + 0.05, wall + boss_d / 2 - 0.05],
          [W * 0.25, top_y], [W * 0.75, top_y]];
power_x = zero0.x + zero_power_x;
camera_x = pcb0.x + 76;                             // right side, beside the Zero
keyhole_pos = [[16, wall + 20], [W - 16, wall + 20]];
tslot_z0 = 4;                                       // front end of the camera T-slot
tslot_w = bolt_head_af + 0.5;                       // narrower than the head's corners: it cannot turn
tslot_h = bolt_head_h + 0.5;

echo(str("outer size ", W, " x ", H, " x ", D + back_t, " mm"));

// ---------- helpers ----------
module outline(inset = 0) {
    offset(r = corner_r - inset) offset(delta = -corner_r) square([W, H]);
}

module rounded_rect(size, r) {
    offset(r = r) offset(delta = -r) square(size);
}

module slot_y(x, y0, y1, z0, z1, w) {            // slot through a wall along y, open towards +z
    hull() {
        translate([x, y0, z0 + w / 2]) rotate([-90, 0, 0]) cylinder(d = w, h = y1 - y0);
        translate([x - w / 2, y0, z1]) cube([w, y1 - y0, 0.01]);
    }
}

// ---------- front shell ----------
module bosses2d() {
    for (s = screws) hull() {
        translate(s) circle(d = boss_d);
        if (s.y > H / 2) translate([s.x - boss_d / 2, cav_top - 0.01]) square([boss_d, 0.02]);
        else translate([s.x < W / 2 ? wall - 0.01 : s.x, wall - 0.01])
            square([abs(s.x - (s.x < W / 2 ? wall : W - wall)) + 0.01, s.y - wall + 0.01]);
    }
}

module front() {
    difference() {
        union() {
            difference() {
                hull() {
                    linear_extrude(0.01) outline(edge_chamfer);
                    translate([0, 0, edge_chamfer]) linear_extrude(D - edge_chamfer) outline();
                }
                translate([0, 0, front_t]) linear_extrude(D) intersection() {
                    outline(wall);
                    translate([0, wall]) square([W, cav_top - wall]);
                }
            }
            linear_extrude(D) bosses2d();
            if (camera_mount) tslot();
            // stops under the LCD board's bottom edge (the top bosses stop its top edge)
            for (x = [pcb0.x + 6, pcb0.x + lcd_pcb.x - 14])
                translate([x, pcb0.y - 2.2, 0]) cube([8, 2.2 - clr, z_pcb_back]);
        }
        // display window, chamfered towards the face
        translate(concat(pcb0 + lcd_aa_center, -0.01)) hull() {
            linear_extrude(0.01) centred_rect(lcd_aa + [2, 2] * (window_margin + window_chamfer), 1);
            translate([0, 0, window_chamfer]) linear_extrude(front_t)
                centred_rect(lcd_aa + [2, 2] * window_margin, 0.5);
        }
        // screw pilots
        for (s = screws) translate(concat(s, front_t + 1)) cylinder(d = screw_pilot, h = D);
        // power cable, bottom wall
        slot_y(power_x, -1, wall + 1, D - cable_slot_h, D + 1, cable_w);
        // camera cable, top wall
        slot_y(camera_x, cav_top - 1, H + 1, D - cable_slot_h, D + 1, cable_w);
        // micro-SD access, left wall (open to the back edge)
        translate([-1, zero0.y + zero_sd_y - 7, z_zero_top - 4]) cube([wall + 2, 14, D]);
        // 1/4" bolt shank through the top wall, slides along the depth
        if (camera_mount) hull() for (z = [tslot_z0 + 4, D + 4])
            translate([W / 2, cav_top - 1, z]) rotate([-90, 0, 0]) cylinder(d = 6.8, h = top_wall + 2);
    }
}

// channel under the top wall that holds the camera bolt's hex head (slides in from the back)
module tslot() {
    rail = 1.6; floor_t = 1.2;
    translate([W / 2 - tslot_w / 2 - rail, cav_top - tslot_h - floor_t, tslot_z0 - rail]) difference() {
        cube([tslot_w + 2 * rail, tslot_h + floor_t + 0.01, D - tslot_z0 + rail]);
        translate([rail, floor_t, rail]) cube([tslot_w, tslot_h + 1, D]);
    }
}

// the display window rectangles are centred
module centred_rect(size, r) translate(-size / 2) rounded_rect(size, r);

// ---------- back cover (modelled in case coordinates, z = D .. D + back_t) ----------
module keyhole2d() {
    circle(d = 8.5);
    translate([-2.1, 0]) square([4.2, 9]);
    translate([0, 9]) circle(d = 4.2);
}

module back() {
    difference() {
        union() {
            translate([0, 0, D]) hull() {
                linear_extrude(back_t - edge_chamfer) outline();
                linear_extrude(back_t) outline(edge_chamfer);
            }
            // posts pressing the Pi Zero (pins locate it in its mounting holes)
            for (h = zero_holes) translate(concat(zero0 + h, z_zero_back)) {
                cylinder(d = 5, h = D - z_zero_back + 0.01);
                translate([0, 0, -1]) cylinder(d = 2.3, h = 1.01);
            }
            // posts pressing the LCD board at its two lower holes
            if (lcd_posts) for (h = [lcd_holes[0], lcd_holes[1]]) translate(concat(pcb0 + h, z_pcb_back)) {
                cylinder(d = 4, h = D - z_pcb_back + 0.01);
                translate([0, 0, -1.2]) cylinder(d = 2.3, h = 1.21);
            }
        }
        for (s = screws) translate(concat(s, D - 1)) {
            cylinder(d = screw_clear, h = back_t + 2);
            translate([0, 0, back_t + 1 - 2]) cylinder(d = screw_head + 0.4, h = 3);
        }
        // vents over the Pi Zero
        for (i = [0 : 4]) translate([zero0.x + 12, zero0.y + 6.5 + i * 4.2, D - 1])
            linear_extrude(back_t + 2) rounded_rect([41, 2.2], 1.0);
        // vents low in the chin, so air flows bottom -> Zero -> top
        for (i = [0 : 2]) translate([W / 2 - 15, wall + 5 + i * 4.2, D - 1])
            linear_extrude(back_t + 2) rounded_rect([30, 2.2], 1.0);
        if (keyholes) for (k = keyhole_pos) translate(concat(k, D - 1)) linear_extrude(back_t + 2) keyhole2d();
    }
}

// ---------- your components, for the fit check (not printed) ----------
// Sizes: LCD and Pi Zero from their drawings; webcam from the Intelbras WCI1080P manual
// (90.0 x 23.5 x 51 mm, pan 360 deg, tilt 0-90 deg, 1/4" tripod thread under the folding clip).
// The webcam body depth, clip and plugs are estimates: see the "Estimates" parameters.

/* [Estimates for the fit check] */
cam = [90.0, 23.5, 24];          // webcam body W x H x D (depth estimated)
cam_foot = [44, 9, 30];          // clip folded flat: length x thickness x width, turned 90 deg
cam_neck = [14, 6];              // pan/tilt joint diameter, height
otg = [14, 20, 7.5];             // micro-USB OTG adapter body: width, length, thickness
usb_a_plug = [16, 28, 8];        // webcam USB-A plug overmould
pwr_plug = [10.5, 18, 7];        // micro-USB power plug overmould
cable_d = 4;
stud_z = D + back_t - cam_foot.z / 2 - 0.5;        // bolt position: foot flush with the back (wall mount)
explode = 0;

// pdf export: render one tagged component at a time, pulled apart along its assembly direction
only = "";
pdf_explode = false;
function pull(tag) =
    !(pdf_explode || part == "exploded") ? [0, 0, 0] :
    search([tag], ["glass", "lcdpcb", "header"])[0] != [] ? [0, 0, 25] :
    search([tag], ["header2", "zero", "silver", "sd", "otg", "usba", "pwr"])[0] != [] ? [0, 0, 50] :
    tag == "bolt" ? [0, 22, 0] :
    search([tag], ["cambody", "lens", "led", "shutter"])[0] != [] ? [0, 45, 0] : [0, 0, 0];
module col(tag, c) if (only == "" || only == tag) translate(pull(tag)) color(c) children();

module port_plug(x, body, len_extra = 0) {          // plug going down from the Zero's port edge
    z = z_zero_top - 1.3;
    translate([zero0.x + x - body.x / 2, zero0.y - body.y - 0.5, z - body.z / 2]) cube(body);
    translate([zero0.x + x - 3.5, zero0.y - 0.5, z - 1.25]) cube([7, 6, 2.5]);  // metal tip, in the port
}

module cable(points) for (i = [0 : len(points) - 2]) hull() {
    translate(points[i]) sphere(d = cable_d, $fn = 16);
    translate(points[i + 1]) sphere(d = cable_d, $fn = 16);
}

module lcd_and_pi() {
    // LCD: touch glass, board with holes, female header
    col("glass", "#222") translate(concat(pcb0 + [1, 1], front_t)) cube([lcd_pcb.x - 2, lcd_pcb.y - 2, lcd_glass_h]);
    col("lcdpcb", "#1d5c2a") translate([0, 0, z_pcb_front]) linear_extrude(lcd_pcb_t) difference() {
        translate(pcb0) square(lcd_pcb);
        for (h = lcd_holes) translate(pcb0 + h) circle(d = 2.75);
    }
    col("header", "#111") translate(concat(zero0 + [7, zero.y - 6], z_pcb_back)) cube([51, 5, header_gap - 2.5]);
    col("header2", "#333") translate(concat(zero0 + [7, zero.y - 6], z_zero_top - 2.5)) cube([51, 5, 2.5]);
    // Pi Zero 2 W (top side facing the LCD) with its SoC module, ports and SD card
    col("zero", "#2e8b3a") translate([0, 0, z_zero_top]) linear_extrude(zero_t) difference() {
        translate(zero0) offset(r = 3) offset(delta = -3) square(zero);
        for (h = zero_holes) translate(zero0 + h) circle(d = 2.75);
    }
    col("silver", "silver") {
        translate(concat(zero0 + [25, 7], z_zero_top - 1.4)) cube([14, 14, 1.4]);
        translate(concat(zero0 + [8, -0.5], z_zero_top - 3.3)) cube([11.2, 7.6, 3.3]);       // mini HDMI
        for (x = [zero_usb_x, zero_power_x])
            translate(concat(zero0 + [x - 4, -1], z_zero_top - 2.6)) cube([8, 5.6, 2.6]);
        translate(concat(zero0 + [1.5, zero_sd_y - 6], z_zero_top - 1.4)) cube([12, 12, 1.4]);
    }
    col("sd", "#3355aa") translate(concat(zero0 + [-2.4, zero_sd_y - 5.5], z_zero_top - 1.3)) cube([15, 11, 1]);
}

module plugs_and_cables() {
    // OTG adapter + webcam USB-A plug on the USB port, power plug on PWR
    col("otg", "#444") port_plug(zero_usb_x, otg);
    col("usba", "#666") translate([0, -otg.y + 1, 0]) port_plug(zero_usb_x, usb_a_plug);
    col("pwr", "#555") port_plug(zero_power_x, pwr_plug);
    zc = z_zero_top - 1.3;
    usb_end = zero0.y - otg.y - usb_a_plug.y + 0.5;
    if (!(pdf_explode || part == "exploded")) col("cables", "#222") {
        // power: straight down and out of the bottom slot
        cable([[power_x, zero0.y - pwr_plug.y, zc], [power_x, -8, zc]]);
        // webcam: from the top slot, down the right side behind the LCD, round to the USB plug
        cable([[camera_x, H + 6, zc], [camera_x, cav_top - 2, zc], [W - wall - 3, pcb0.y - 2, zc],
               [W - wall - 3, wall + 4, zc], [zero0.x + zero_usb_x + 12, wall + 4, zc],
               [zero0.x + zero_usb_x, usb_end, zc]]);
    }
}

module webcam() {
    y0 = H + 0.02;                                  // standing on the top of the case
    // 1/4" bolt in the T-slot (head under the top wall, shank into the clip's tripod thread)
    col("bolt", "gold") translate([W / 2, 0, stud_z]) rotate([-90, 0, 0]) {
        translate([0, 0, cav_top - bolt_head_h - 0.3]) rotate([0, 0, 30]) cylinder(d = bolt_head_af / cos(30), h = bolt_head_h, $fn = 6);
        translate([0, 0, cav_top - 0.3]) cylinder(d = 6.35, h = top_wall + 6);
    }
    col("cambody", "#2a2a2a") {
        // clip folded flat and turned 90 deg, so it fits the case depth
        translate([W / 2 - cam_foot.x / 2, y0, stud_z - cam_foot.z / 2])
            cube(cam_foot);
        translate([W / 2, y0 + cam_foot.y, stud_z]) rotate([-90, 0, 0]) cylinder(d = cam_neck.x, h = cam_neck.y);
        // body
        translate([W / 2 - cam.x / 2, y0 + cam_foot.y + cam_neck.y, stud_z - cam.z / 2])
            hull() for (x = [4, cam.x - 4], y = [4, cam.y - 4])
                translate([x, y, 0]) cylinder(r = 4, h = cam.z);
    }
    // lens, LED, privacy shutter
    col("lens", "#0a0a0a") translate([W / 2, y0 + cam_foot.y + cam_neck.y + cam.y / 2, stud_z - cam.z / 2 - 0.8])
        cylinder(d = 13, h = 1);
    col("led", "lime") translate([W / 2 - 22, y0 + cam_foot.y + cam_neck.y + cam.y / 2, stud_z - cam.z / 2 - 0.5])
        cylinder(d = 2, h = 0.6);
    col("shutter", "#555") translate([W / 2 - 6, y0 + cam_foot.y + cam_neck.y + cam.y - 0.5, stud_z - 3]) cube([12, 2, 6]);
}

check = -1;                        // collisions: -1 = all, or one component 0..4
module checked(i) {
    if (i == 0) lcd_and_pi();
    if (i == 1) port_plug(zero_usb_x, otg);
    if (i == 2) translate([0, -otg.y + 1, 0]) port_plug(zero_usb_x, usb_a_plug);
    if (i == 3) port_plug(zero_power_x, pwr_plug);
    if (i == 4) webcam();
}

module components() { lcd_and_pi(); plugs_and_cables(); webcam(); }

module testfit() intersection() {
    front();
    translate([-1, -1, -1]) cube([W + 2, H + 2, front_t + 1.5 + 1]);
}

// back cover rotated so its outer face lies on the bed
module back_print() translate([0, H, D + back_t]) rotate([180, 0, 0]) back();

upright = false;                    // renders only: stand the model up (screen facing +y, top facing +z)
module view() if (upright) rotate([90, 0, 0]) children(); else children();

view() {
if (part == "front") front();
else if (part == "back") back_print();
else if (part == "testfit") testfit();
else if (part == "print") { front(); translate([W + 10, 0, 0]) back_print(); }
else if (part == "collisions")      // should render empty: the case against each component (not the cables)
    intersection() {
        union() { front(); back(); }
        union() for (i = [0 : 4]) if (check < 0 || check == i) checked(i);
    }
else if (part == "piece") {         // pdf export, see tools/case_3d_pdf.py
    if (only == "front") front();
    else if (only == "back") translate([0, 0, 80]) back();
    else { lcd_and_pi(); plugs_and_cables(); webcam(); }
}
else if (part == "exploded") {      // the 3D PDF's layout, as one model
    color("#ebebe6") front();
    color("#ccd1d6") translate([0, 0, 80]) back();
    lcd_and_pi(); plugs_and_cables(); webcam();
}
else if (part == "section")         // assembly cut through the OTG adapter and the camera bolt
    intersection() {
        union() { color("#e8e8e8") front(); components(); color("#d0d0d0") back(); }
        translate([-50, -50, -50]) cube([zero0.x + zero_usb_x + 50, 300, 200]);
    }
else {                              // assembly; set explode > 0 to pull the back off
    color("#e8e8e8", 0.55) front();
    components();
    color("#d0d0d0", 0.55) translate([0, 0, explode]) back();
}
}
